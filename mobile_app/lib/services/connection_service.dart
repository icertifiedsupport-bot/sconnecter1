import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:path_provider/path_provider.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:uuid/uuid.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../models/chat_item.dart';

class ConnectionService extends ChangeNotifier {
  static const _kRelayUrl = 'relay_url';
  static const _kRoomId = 'room_id';
  static const _kSecretToken = 'secret_token';
  static const _kStreamFps = 'stream_fps';
  static const _kStreamQuality = 'stream_quality';
  static const _kChatHistory = 'chat_history_v1';

  final _uuid = const Uuid();

  static const _defaultRelayUrl = 'wss://talented-compassion-production-94dce489.up.railway.app';

  String relayUrl = _defaultRelayUrl;
  String roomId = 'my-laptop-room';
  String secretToken = '';
  int streamFps = 12;
  int streamQuality = 40;

  bool isConnected = false;
  bool isHostOnline = false;
  bool isStreaming = false;
  String statusText = 'Not configured';
  Uint8List? latestScreenFrame;
  int latestFrameWidth = 16;
  int latestFrameHeight = 9;

  final List<ChatItem> messages = [];

  WebSocketChannel? _channel;
  StreamSubscription? _sub;
  Timer? _reconnectTimer;
  Timer? _pingTimer;
  bool _manualDisconnect = false;
  int _backoffSeconds = 1;

  // Mouse move throttling (~45Hz -> 22ms)
  double _pendingDx = 0;
  double _pendingDy = 0;
  Timer? _mouseThrottleTimer;

  Future<void> init() async {
    final prefs = await SharedPreferences.getInstance();
    relayUrl = prefs.getString(_kRelayUrl) ?? _defaultRelayUrl;
    roomId = prefs.getString(_kRoomId) ?? 'my-laptop-room';
    secretToken = prefs.getString(_kSecretToken) ?? '';
    streamFps = prefs.getInt(_kStreamFps) ?? 8;
    streamQuality = prefs.getInt(_kStreamQuality) ?? 45;

    final rawHistory = prefs.getString(_kChatHistory);
    if (rawHistory != null && rawHistory.isNotEmpty) {
      try {
        final decoded = jsonDecode(rawHistory) as List<dynamic>;
        messages.clear();
        for (final entry in decoded) {
          if (entry is Map<String, dynamic>) {
            messages.add(ChatItem.fromJson(entry));
          }
        }
      } catch (_) {}
    }
    notifyListeners();

    if (relayUrl.isNotEmpty && secretToken.isNotEmpty) {
      connect();
    }
  }

  Future<void> _persistMessages() async {
    final prefs = await SharedPreferences.getInstance();
    final encoded = jsonEncode(messages.map((m) => m.toJson()).toList());
    await prefs.setString(_kChatHistory, encoded);
  }

  Future<void> saveSettings({
    required String url,
    required String room,
    required String token,
    required int fps,
    required int quality,
  }) async {
    relayUrl = url.trim();
    roomId = room.trim();
    secretToken = token.trim();
    streamFps = fps;
    streamQuality = quality;

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_kRelayUrl, relayUrl);
    await prefs.setString(_kRoomId, roomId);
    await prefs.setString(_kSecretToken, secretToken);
    await prefs.setInt(_kStreamFps, streamFps);
    await prefs.setInt(_kStreamQuality, streamQuality);

    notifyListeners();
    connect();
  }

  void connect() {
    _manualDisconnect = false;
    _reconnectTimer?.cancel();
    _cleanupSocket();

    if (relayUrl.isEmpty || secretToken.isEmpty) {
      statusText = 'Enter Relay URL & Token in Settings';
      notifyListeners();
      return;
    }

    try {
      statusText = 'Connecting...';
      notifyListeners();

      final uri = Uri.parse(relayUrl);
      _channel = WebSocketChannel.connect(uri);

      _sub = _channel!.stream.listen(
        _handleIncoming,
        onError: (err) {
          statusText = 'Connection error';
          _onDisconnected();
        },
        onDone: () {
          statusText = 'Disconnected';
          _onDisconnected();
        },
      );

      // Send auth handshake
      _sendRaw({
        'type': 'auth',
        'token': secretToken,
        'room': roomId,
        'role': 'client',
      });

      _pingTimer?.cancel();
      _pingTimer = Timer.periodic(const Duration(seconds: 20), (_) {
        _sendRaw({'type': 'ping', 'ts': DateTime.now().millisecondsSinceEpoch});
      });
    } catch (e) {
      statusText = 'Invalid URL';
      _onDisconnected();
    }
  }

  void disconnect() {
    _manualDisconnect = true;
    _reconnectTimer?.cancel();
    _cleanupSocket();
    isConnected = false;
    isHostOnline = false;
    isStreaming = false;
    statusText = 'Disconnected';
    notifyListeners();
  }

  void _cleanupSocket() {
    _pingTimer?.cancel();
    _sub?.cancel();
    _channel?.sink.close();
    _sub = null;
    _channel = null;
  }

  void _onDisconnected() {
    _cleanupSocket();
    isConnected = false;
    isHostOnline = false;
    isStreaming = false;
    notifyListeners();

    if (!_manualDisconnect && relayUrl.isNotEmpty && secretToken.isNotEmpty) {
      final wait = _backoffSeconds;
      _backoffSeconds = (_backoffSeconds * 2).clamp(1, 30);
      statusText = 'Reconnecting in ${wait}s...';
      notifyListeners();
      _reconnectTimer = Timer(Duration(seconds: wait), connect);
    }
  }

  Future<void> _handleIncoming(dynamic raw) async {
    if (raw is! String) return;
    try {
      final msg = jsonDecode(raw) as Map<String, dynamic>;
      final type = msg['type'] as String?;

      switch (type) {
        case 'auth_ok':
          isConnected = true;
          _backoffSeconds = 1;
          isHostOnline = msg['hostOnline'] == true;
          statusText = isHostOnline ? 'Laptop Online' : 'Relay Connected (Laptop Offline)';
          notifyListeners();
          if (isHostOnline) {
            setScreenStream(true);
          }
          break;

        case 'host_status':
          isHostOnline = msg['online'] == true;
          if (!isHostOnline) {
            isStreaming = false;
          } else if (!isStreaming) {
            setScreenStream(true);
          }
          statusText = isHostOnline ? 'Laptop Online' : 'Laptop Offline';
          notifyListeners();
          break;

        case 'error':
          statusText = msg['message']?.toString() ?? 'Server error';
          notifyListeners();
          break;

        case 'screen_frame':
          final b64 = msg['data'] as String?;
          if (b64 != null && b64.isNotEmpty) {
            latestScreenFrame = base64Decode(b64);
            final fw = msg['width'] as int?;
            final fh = msg['height'] as int?;
            if (fw != null && fh != null && fw > 0 && fh > 0) {
              latestFrameWidth = fw;
              latestFrameHeight = fh;
            }
            notifyListeners();
          }
          break;

        case 'chat_text':
          final text = msg['text']?.toString() ?? '';
          if (text.isNotEmpty) {
            messages.add(
              ChatItem(
                id: msg['id']?.toString() ?? _uuid.v4(),
                kind: ChatItemKind.text,
                sender: 'laptop',
                timestamp: DateTime.now(),
                text: text,
              ),
            );
            notifyListeners();
            unawaited(_persistMessages());
          }
          break;

        case 'voice_note':
          final b64 = msg['audio_b64']?.toString() ?? '';
          final fmt = (msg['format']?.toString() ?? 'wav').replaceAll('.', '');
          if (b64.isNotEmpty) {
            final dir = await getApplicationDocumentsDirectory();
            final file = File(
              '${dir.path}/vn_${DateTime.now().millisecondsSinceEpoch}.$fmt',
            );
            await file.writeAsBytes(base64Decode(b64));
            messages.add(
              ChatItem(
                id: msg['id']?.toString() ?? _uuid.v4(),
                kind: ChatItemKind.voice,
                sender: 'laptop',
                timestamp: DateTime.now(),
                localAudioPath: file.path,
                durationMs: msg['duration_ms'] as int?,
              ),
            );
            notifyListeners();
            unawaited(_persistMessages());
          }
          break;

        case 'image_share':
          final b64 = msg['image_b64']?.toString() ?? '';
          final ext = (msg['format']?.toString() ?? 'jpg').replaceAll('.', '');
          if (b64.isNotEmpty) {
            final dir = await getApplicationDocumentsDirectory();
            final file = File(
              '${dir.path}/img_${DateTime.now().millisecondsSinceEpoch}.$ext',
            );
            await file.writeAsBytes(base64Decode(b64));
            messages.add(
              ChatItem(
                id: msg['id']?.toString() ?? _uuid.v4(),
                kind: ChatItemKind.image,
                sender: 'laptop',
                timestamp: DateTime.now(),
                localImagePath: file.path,
              ),
            );
            notifyListeners();
            unawaited(_persistMessages());
          }
          break;
      }
    } catch (_) {
      // Ignore malformed frames
    }
  }

  void _sendRaw(Map<String, dynamic> payload) {
    if (_channel == null) return;
    try {
      _channel!.sink.add(jsonEncode(payload));
    } catch (_) {}
  }

  void sendMouseMove(double dx, double dy) {
    _pendingDx += dx;
    _pendingDy += dy;
    if (_mouseThrottleTimer?.isActive ?? false) return;

    _mouseThrottleTimer = Timer(const Duration(milliseconds: 22), () {
      if (_pendingDx != 0 || _pendingDy != 0) {
        _sendRaw({
          'type': 'mouse_move',
          'dx': _pendingDx,
          'dy': _pendingDy,
        });
        _pendingDx = 0;
        _pendingDy = 0;
      }
    });
  }

  void sendMouseClick(String button, {double dy = 0}) {
    _sendRaw({
      'type': 'mouse_click',
      'button': button,
      if (button == 'scroll') 'dy': dy,
    });
  }

  void sendTapScreen(double xNorm, double yNorm, {bool doubleTap = false}) {
    _sendRaw({
      'type': 'tap_screen',
      'x_norm': xNorm.clamp(0.0, 1.0),
      'y_norm': yNorm.clamp(0.0, 1.0),
      if (doubleTap) 'double': true,
    });
  }

  void sendKeyboardType(String text) {
    if (text.isEmpty) return;
    _sendRaw({'type': 'keyboard_type', 'text': text});
  }

  void sendKeyboardKey(String key) {
    _sendRaw({'type': 'keyboard_key', 'key': key});
  }

  void sendSystemAction(String action) {
    _sendRaw({'type': 'system_action', 'action': action});
  }

  void setScreenStream(bool enabled) {
    isStreaming = enabled;
    _sendRaw({
      'type': 'stream_control',
      'enabled': enabled,
      'fps': streamFps,
      'quality': streamQuality,
    });
    notifyListeners();
  }

  void sendChatText(String text) {
    final trimmed = text.trim();
    if (trimmed.isEmpty) return;
    final id = _uuid.v4();
    messages.add(
      ChatItem(
        id: id,
        kind: ChatItemKind.text,
        sender: 'mobile',
        timestamp: DateTime.now(),
        text: trimmed,
      ),
    );
    notifyListeners();
    unawaited(_persistMessages());
    _sendRaw({
      'type': 'chat_text',
      'id': id,
      'text': trimmed,
      'sender': 'mobile',
      'ts': DateTime.now().millisecondsSinceEpoch,
    });
  }

  Future<void> sendVoiceNote(String filePath, int durationMs) async {
    final file = File(filePath);
    if (!await file.exists()) return;
    final bytes = await file.readAsBytes();
    final b64 = base64Encode(bytes);
    final id = _uuid.v4();

    // Save persistently in app documents directory
    final docsDir = await getApplicationDocumentsDirectory();
    final savedFile = File('${docsDir.path}/vn_sent_${DateTime.now().millisecondsSinceEpoch}.wav');
    await savedFile.writeAsBytes(bytes);

    messages.add(
      ChatItem(
        id: id,
        kind: ChatItemKind.voice,
        sender: 'mobile',
        timestamp: DateTime.now(),
        localAudioPath: savedFile.path,
        durationMs: durationMs,
      ),
    );
    notifyListeners();
    unawaited(_persistMessages());

    _sendRaw({
      'type': 'voice_note',
      'id': id,
      'audio_b64': b64,
      'format': 'wav',
      'duration_ms': durationMs,
      'sender': 'mobile',
      'ts': DateTime.now().millisecondsSinceEpoch,
    });
  }

  Future<void> sendImageFile(String filePath) async {
    final file = File(filePath);
    if (!await file.exists()) return;
    final bytes = await file.readAsBytes();
    final b64 = base64Encode(bytes);
    final ext = filePath.split('.').last.toLowerCase();
    final fmt = (ext == 'png' || ext == 'webp' || ext == 'jpg' || ext == 'jpeg') ? ext : 'jpg';
    final id = _uuid.v4();

    final docsDir = await getApplicationDocumentsDirectory();
    final savedFile = File('${docsDir.path}/img_sent_${DateTime.now().millisecondsSinceEpoch}.$fmt');
    await savedFile.writeAsBytes(bytes);

    messages.add(
      ChatItem(
        id: id,
        kind: ChatItemKind.image,
        sender: 'mobile',
        timestamp: DateTime.now(),
        localImagePath: savedFile.path,
      ),
    );
    notifyListeners();
    unawaited(_persistMessages());

    _sendRaw({
      'type': 'image_share',
      'id': id,
      'image_b64': b64,
      'format': fmt,
      'sender': 'mobile',
      'ts': DateTime.now().millisecondsSinceEpoch,
    });
  }

  void clearMessages() {
    messages.clear();
    notifyListeners();
    unawaited(_persistMessages());
  }

  @override
  void dispose() {
    _mouseThrottleTimer?.cancel();
    _reconnectTimer?.cancel();
    _cleanupSocket();
    super.dispose();
  }
}
