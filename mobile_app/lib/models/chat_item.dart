enum ChatItemKind { text, voice }

class ChatItem {
  final String id;
  final ChatItemKind kind;
  final String sender; // 'mobile' or 'laptop'
  final DateTime timestamp;
  final String? text;
  final String? localAudioPath;
  final int? durationMs;

  const ChatItem({
    required this.id,
    required this.kind,
    required this.sender,
    required this.timestamp,
    this.text,
    this.localAudioPath,
    this.durationMs,
  });

  bool get isFromMobile => sender == 'mobile';
}
