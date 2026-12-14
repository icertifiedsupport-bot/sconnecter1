import 'package:flutter/material.dart';
import '../services/connection_service.dart';

class SettingsScreen extends StatefulWidget {
  final ConnectionService service;

  const SettingsScreen({super.key, required this.service});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  late final TextEditingController _urlCtrl;
  late final TextEditingController _roomCtrl;
  late final TextEditingController _tokenCtrl;
  late int _fps;
  late int _quality;
  bool _obscureToken = true;

  @override
  void initState() {
    super.initState();
    _urlCtrl = TextEditingController(text: widget.service.relayUrl);
    _roomCtrl = TextEditingController(text: widget.service.roomId);
    _tokenCtrl = TextEditingController(text: widget.service.secretToken);
    _fps = widget.service.streamFps;
    _quality = widget.service.streamQuality;
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    _roomCtrl.dispose();
    _tokenCtrl.dispose();
    super.dispose();
  }

  Future<void> _saveAndConnect() async {
    await widget.service.saveSettings(
      url: _urlCtrl.text,
      room: _roomCtrl.text,
      token: _tokenCtrl.text,
      fps: _fps,
      quality: _quality,
    );
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Settings saved. Connecting...')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.service,
      builder: (context, _) {
        final svc = widget.service;
        return SingleChildScrollView(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Card(
                child: ListTile(
                  leading: Icon(
                    svc.isHostOnline ? Icons.laptop_mac_rounded : Icons.cloud_off_rounded,
                    color: svc.isHostOnline ? Colors.greenAccent : Colors.amber,
                  ),
                  title: Text(svc.statusText),
                  subtitle: Text(svc.isConnected ? 'Relay connected' : 'Relay disconnected'),
                ),
              ),
              const SizedBox(height: 16),
              TextField(
                controller: _urlCtrl,
                decoration: const InputDecoration(
                  labelText: 'Relay URL',
                  hintText: 'wss://your-relay.onrender.com or ws://192.168.1.10:8765',
                  border: OutlineInputBorder(),
                ),
                keyboardType: TextInputType.url,
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _roomCtrl,
                decoration: const InputDecoration(
                  labelText: 'Room ID',
                  hintText: 'my-laptop-room',
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _tokenCtrl,
                obscureText: _obscureToken,
                decoration: InputDecoration(
                  labelText: 'Secret Token',
                  border: const OutlineInputBorder(),
                  suffixIcon: IconButton(
                    icon: Icon(_obscureToken ? Icons.visibility : Icons.visibility_off),
                    onPressed: () => setState(() => _obscureToken = !_obscureToken),
                  ),
                ),
              ),
              const SizedBox(height: 20),
              Text('Screen Stream FPS: $_fps'),
              Slider(
                value: _fps.toDouble(),
                min: 2,
                max: 15,
                divisions: 13,
                label: '$_fps FPS',
                onChanged: (v) => setState(() => _fps = v.round()),
              ),
              Text('Screen JPEG Quality: $_quality%'),
              Slider(
                value: _quality.toDouble(),
                min: 20,
                max: 85,
                divisions: 13,
                label: '$_quality%',
                onChanged: (v) => setState(() => _quality = v.round()),
              ),
              const SizedBox(height: 16),
              FilledButton.icon(
                onPressed: _saveAndConnect,
                icon: const Icon(Icons.save_rounded),
                label: const Text('Save & Connect'),
              ),
              const SizedBox(height: 8),
              if (svc.isConnected)
                OutlinedButton.icon(
                  onPressed: svc.disconnect,
                  icon: const Icon(Icons.link_off_rounded),
                  label: const Text('Disconnect'),
                ),
            ],
          ),
        );
      },
    );
  }
}
