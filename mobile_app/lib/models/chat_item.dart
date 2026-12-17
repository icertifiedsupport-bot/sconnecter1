enum ChatItemKind { text, voice, image }

class ChatItem {
  final String id;
  final ChatItemKind kind;
  final String sender; // 'mobile' or 'laptop'
  final DateTime timestamp;
  final String? text;
  final String? localAudioPath;
  final int? durationMs;
  final String? localImagePath;

  const ChatItem({
    required this.id,
    required this.kind,
    required this.sender,
    required this.timestamp,
    this.text,
    this.localAudioPath,
    this.durationMs,
    this.localImagePath,
  });

  bool get isFromMobile => sender == 'mobile';

  Map<String, dynamic> toJson() => {
        'id': id,
        'kind': kind.name,
        'sender': sender,
        'timestamp': timestamp.millisecondsSinceEpoch,
        if (text != null) 'text': text,
        if (localAudioPath != null) 'localAudioPath': localAudioPath,
        if (durationMs != null) 'durationMs': durationMs,
        if (localImagePath != null) 'localImagePath': localImagePath,
      };

  factory ChatItem.fromJson(Map<String, dynamic> json) {
    final kindName = json['kind']?.toString() ?? 'text';
    final kind = ChatItemKind.values.firstWhere(
      (k) => k.name == kindName,
      orElse: () => ChatItemKind.text,
    );
    return ChatItem(
      id: json['id']?.toString() ?? '',
      kind: kind,
      sender: json['sender']?.toString() ?? 'mobile',
      timestamp: DateTime.fromMillisecondsSinceEpoch(
        (json['timestamp'] as int?) ?? DateTime.now().millisecondsSinceEpoch,
      ),
      text: json['text']?.toString(),
      localAudioPath: json['localAudioPath']?.toString(),
      durationMs: json['durationMs'] as int?,
      localImagePath: json['localImagePath']?.toString(),
    );
  }
}
