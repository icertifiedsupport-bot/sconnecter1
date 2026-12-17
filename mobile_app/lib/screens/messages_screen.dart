import 'dart:async';
import 'dart:io';
import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

import '../models/chat_item.dart';
import '../services/connection_service.dart';

class MessagesScreen extends StatefulWidget {
  final ConnectionService service;

  const MessagesScreen({super.key, required this.service});

  @override
  State<MessagesScreen> createState() => _MessagesScreenState();
}

class _MessagesScreenState extends State<MessagesScreen> {
  final _textController = TextEditingController();
  final _scrollController = ScrollController();
  final _recorder = AudioRecorder();
  final _player = AudioPlayer();
  final _picker = ImagePicker();

  bool _isRecording = false;
  DateTime? _recordStartTime;
  Timer? _recTicker;
  int _recSeconds = 0;

  String? _playingItemId;
  Duration _playPos = Duration.zero;
  Duration _playDur = Duration.zero;

  @override
  void initState() {
    super.initState();
    _player.onPositionChanged.listen((pos) {
      if (mounted) setState(() => _playPos = pos);
    });
    _player.onDurationChanged.listen((dur) {
      if (mounted) setState(() => _playDur = dur);
    });
    _player.onPlayerComplete.listen((_) {
      if (mounted) {
        setState(() {
          _playingItemId = null;
          _playPos = Duration.zero;
        });
      }
    });
  }

  @override
  void dispose() {
    _recTicker?.cancel();
    _textController.dispose();
    _scrollController.dispose();
    _recorder.dispose();
    _player.dispose();
    super.dispose();
  }

  String _formatTime(DateTime dt) {
    final hour12 = dt.hour % 12 == 0 ? 12 : dt.hour % 12;
    final min = dt.minute.toString().padLeft(2, '0');
    final period = dt.hour >= 12 ? 'PM' : 'AM';
    return '$hour12:$min $period';
  }

  String _formatDurationMs(int ms) {
    final totalSecs = (ms / 1000).round();
    final mins = totalSecs ~/ 60;
    final secs = (totalSecs % 60).toString().padLeft(2, '0');
    return '$mins:$secs';
  }

  Future<void> _pickAndSendImage() async {
    final picked = await _picker.pickImage(
      source: ImageSource.gallery,
      imageQuality: 85,
      maxWidth: 1920,
    );
    if (picked != null) {
      await widget.service.sendImageFile(picked.path);
    }
  }

  void _openImageViewer(String path) {
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => Scaffold(
          backgroundColor: Colors.black,
          appBar: AppBar(backgroundColor: Colors.black87, title: const Text('Image')),
          body: Center(
            child: InteractiveViewer(
              minScale: 0.5,
              maxScale: 5.0,
              child: Image.file(File(path)),
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _toggleRecord() async {
    if (_isRecording) {
      _recTicker?.cancel();
      final path = await _recorder.stop();
      final elapsedMs = _recordStartTime != null
          ? DateTime.now().difference(_recordStartTime!).inMilliseconds
          : 0;
      setState(() {
        _isRecording = false;
        _recordStartTime = null;
        _recSeconds = 0;
      });
      if (path != null && path.isNotEmpty) {
        await widget.service.sendVoiceNote(path, elapsedMs);
      }
      return;
    }

    final hasPermission = await _recorder.hasPermission();
    if (!hasPermission) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Microphone permission is required for voice notes.')),
        );
      }
      return;
    }

    final dir = await getTemporaryDirectory();
    final outPath = '${dir.path}/rec_${DateTime.now().millisecondsSinceEpoch}.wav';

    await _recorder.start(
      const RecordConfig(
        encoder: AudioEncoder.wav,
        sampleRate: 16000,
        numChannels: 1,
      ),
      path: outPath,
    );

    setState(() {
      _isRecording = true;
      _recordStartTime = DateTime.now();
      _recSeconds = 0;
    });
    _recTicker = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) setState(() => _recSeconds++);
    });
  }

  Future<void> _togglePlay(ChatItem item) async {
    final path = item.localAudioPath;
    if (path == null) return;

    if (_playingItemId == item.id) {
      await _player.stop();
      setState(() {
        _playingItemId = null;
        _playPos = Duration.zero;
      });
      return;
    }

    await _player.stop();
    await _player.play(DeviceFileSource(path));
    setState(() {
      _playingItemId = item.id;
      _playPos = Duration.zero;
    });
  }

  void _sendText() {
    final text = _textController.text.trim();
    if (text.isEmpty) return;
    widget.service.sendChatText(text);
    _textController.clear();
  }

  @override
  Widget build(BuildContext context) {
    final svc = widget.service;

    return Column(
      children: [
        // Top Sub-bar
        Padding(
          padding: const EdgeInsets.fromLTRB(14, 4, 14, 4),
          child: Row(
            children: [
              const Text(
                'Text, Images & Voice Sync (Saved)',
                style: TextStyle(fontSize: 12, color: Color(0xFF94A3B8), fontWeight: FontWeight.w500),
              ),
              const Spacer(),
              TextButton.icon(
                onPressed: svc.messages.isEmpty ? null : svc.clearMessages,
                icon: const Icon(Icons.delete_sweep_rounded, size: 16),
                label: const Text('Clear', style: TextStyle(fontSize: 12)),
              ),
            ],
          ),
        ),
        Expanded(
          child: ListenableBuilder(
            listenable: svc,
            builder: (context, _) {
              final items = svc.messages;
              if (items.isEmpty) {
                return const Center(
                  child: Text(
                    'Send text (auto-copies to laptop clipboard),\nshare images, or record a voice note.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: Color(0xFF64748B)),
                  ),
                );
              }
              return ListView.builder(
                controller: _scrollController,
                padding: const EdgeInsets.all(12),
                itemCount: items.length,
                itemBuilder: (context, idx) {
                  final item = items[idx];
                  final isMe = item.isFromMobile;
                  final senderLabel = isMe ? 'You' : 'Laptop';
                  final timeStr = _formatTime(item.timestamp);

                  return Align(
                    alignment: isMe ? Alignment.centerRight : Alignment.centerLeft,
                    child: Container(
                      margin: const EdgeInsets.symmetric(vertical: 5),
                      padding: const EdgeInsets.all(12),
                      constraints: BoxConstraints(
                        maxWidth: MediaQuery.of(context).size.width * 0.80,
                      ),
                      decoration: BoxDecoration(
                        color: isMe ? const Color(0xFF312E81) : const Color(0xFF1E293B),
                        borderRadius: BorderRadius.circular(14),
                        border: Border.all(
                          color: isMe ? const Color(0xFF4F46E5) : const Color(0xFF334155),
                        ),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Text(
                                '$senderLabel • $timeStr',
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w600,
                                  color: isMe ? const Color(0xFFA5B4FC) : const Color(0xFF22D3EE),
                                ),
                              ),
                              if (item.kind == ChatItemKind.text) ...[
                                const SizedBox(width: 10),
                                InkWell(
                                  onTap: () {
                                    Clipboard.setData(ClipboardData(text: item.text ?? ''));
                                    ScaffoldMessenger.of(context).showSnackBar(
                                      const SnackBar(
                                        content: Text('Copied to clipboard'),
                                        duration: Duration(seconds: 1),
                                      ),
                                    );
                                  },
                                  child: const Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Icon(Icons.copy_rounded, size: 13, color: Colors.white70),
                                      SizedBox(width: 3),
                                      Text('Copy', style: TextStyle(fontSize: 11, color: Colors.white70)),
                                    ],
                                  ),
                                ),
                              ],
                            ],
                          ),
                          const SizedBox(height: 6),
                          if (item.kind == ChatItemKind.text)
                            Text(
                              item.text ?? '',
                              style: const TextStyle(color: Color(0xFFF1F5F9), fontSize: 14),
                            )
                          else if (item.kind == ChatItemKind.image)
                            Builder(
                              builder: (_) {
                                final imgPath = item.localImagePath;
                                if (imgPath == null || !File(imgPath).existsSync()) {
                                  return const Text(
                                    'Image unavailable',
                                    style: TextStyle(color: Colors.white54),
                                  );
                                }
                                return GestureDetector(
                                  onTap: () => _openImageViewer(imgPath),
                                  child: ClipRRect(
                                    borderRadius: BorderRadius.circular(10),
                                    child: Image.file(
                                      File(imgPath),
                                      width: 210,
                                      height: 210,
                                      fit: BoxFit.cover,
                                    ),
                                  ),
                                );
                              },
                            )
                          else
                            Builder(
                              builder: (_) {
                                final isPlaying = _playingItemId == item.id;
                                final totalMs = _playDur.inMilliseconds > 0 && isPlaying
                                    ? _playDur.inMilliseconds
                                    : (item.durationMs ?? 1);
                                final progress = isPlaying
                                    ? (_playPos.inMilliseconds / totalMs).clamp(0.0, 1.0)
                                    : 0.0;
                                return Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    IconButton(
                                      visualDensity: VisualDensity.compact,
                                      icon: Icon(
                                        isPlaying
                                            ? Icons.stop_circle_rounded
                                            : Icons.play_circle_fill_rounded,
                                        color: const Color(0xFF06B6D4),
                                        size: 32,
                                      ),
                                      onPressed: () => _togglePlay(item),
                                    ),
                                    const SizedBox(width: 6),
                                    SizedBox(
                                      width: 120,
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          LinearProgressIndicator(
                                            value: progress,
                                            backgroundColor: const Color(0xFF334155),
                                            color: const Color(0xFF06B6D4),
                                          ),
                                          const SizedBox(height: 4),
                                          Text(
                                            item.durationMs != null
                                                ? _formatDurationMs(item.durationMs!)
                                                : 'Voice Note',
                                            style: const TextStyle(fontSize: 11, color: Colors.white70),
                                          ),
                                        ],
                                      ),
                                    ),
                                  ],
                                );
                              },
                            ),
                        ],
                      ),
                    ),
                  );
                },
              );
            },
          ),
        ),
        SafeArea(
          top: false,
          child: Container(
            padding: const EdgeInsets.fromLTRB(10, 8, 10, 12),
            decoration: const BoxDecoration(
              color: Color(0xFF0B1120),
              border: Border(top: BorderSide(color: Color(0xFF1E293B))),
            ),
            child: Row(
              children: [
                IconButton.filledTonal(
                  onPressed: _pickAndSendImage,
                  icon: const Icon(Icons.image_rounded),
                  tooltip: 'Share Image',
                ),
                const SizedBox(width: 6),
                IconButton.filledTonal(
                  onPressed: _toggleRecord,
                  style: IconButton.styleFrom(
                    backgroundColor: _isRecording ? const Color(0xFFDC2626) : const Color(0xFF1E293B),
                  ),
                  icon: Icon(_isRecording ? Icons.stop_rounded : Icons.mic_rounded),
                  tooltip: _isRecording ? 'Stop & Send' : 'Record Voice Note',
                ),
                if (_isRecording) ...[
                  const SizedBox(width: 6),
                  Text(
                    '● ${_recSeconds ~/ 60}:${(_recSeconds % 60).toString().padLeft(2, '0')}',
                    style: const TextStyle(
                      color: Color(0xFFEF4444),
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ],
                const SizedBox(width: 6),
                Expanded(
                  child: TextField(
                    controller: _textController,
                    decoration: const InputDecoration(
                      hintText: 'Type message or link...',
                      isDense: true,
                      border: OutlineInputBorder(),
                    ),
                    onSubmitted: (_) => _sendText(),
                  ),
                ),
                const SizedBox(width: 6),
                IconButton.filled(
                  onPressed: _sendText,
                  icon: const Icon(Icons.send_rounded),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
