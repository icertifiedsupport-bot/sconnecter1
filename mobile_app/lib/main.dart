import 'package:flutter/material.dart';

import 'screens/messages_screen.dart';
import 'screens/remote_screen.dart';
import 'screens/settings_screen.dart';
import 'services/connection_service.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const SConnectorApp());
}

const kSlateBg = Color(0xFF0F172A);
const kSlateCard = Color(0xFF1E293B);
const kCyanAccent = Color(0xFF06B6D4);
const kIndigoAccent = Color(0xFF6366F1);

class SConnectorApp extends StatefulWidget {
  const SConnectorApp({super.key});

  @override
  State<SConnectorApp> createState() => _SConnectorAppState();
}

class _SConnectorAppState extends State<SConnectorApp> {
  final ConnectionService _connectionService = ConnectionService();
  int _selectedIndex = 0;

  @override
  void initState() {
    super.initState();
    _connectionService.init();
  }

  @override
  void dispose() {
    _connectionService.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'S.Connector',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        brightness: Brightness.dark,
        scaffoldBackgroundColor: kSlateBg,
        colorScheme: const ColorScheme.dark(
          primary: kCyanAccent,
          secondary: kIndigoAccent,
          surface: kSlateCard,
        ),
        cardTheme: CardThemeData(
          color: kSlateCard,
          elevation: 0,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
            side: const BorderSide(color: Color(0xFF334155), width: 1),
          ),
        ),
        appBarTheme: const AppBarTheme(
          backgroundColor: kSlateBg,
          elevation: 0,
          scrolledUnderElevation: 0,
        ),
        navigationBarTheme: const NavigationBarThemeData(
          backgroundColor: Color(0xFF0B1120),
          indicatorColor: Color(0xFF1E293B),
        ),
      ),
      home: Builder(
        builder: (navContext) => Scaffold(
          appBar: AppBar(
            titleSpacing: 12,
            title: ListenableBuilder(
              listenable: _connectionService,
              builder: (context, _) {
                final online = _connectionService.isHostOnline;
                final connected = _connectionService.isConnected;
                final dotColor = online
                    ? const Color(0xFF22C55E)
                    : (connected ? const Color(0xFFF59E0B) : const Color(0xFFEF4444));
                final statusLabel = online
                    ? 'Laptop Online'
                    : (connected ? 'Laptop Offline' : 'Disconnected');
                return Row(
                  children: [
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                      decoration: BoxDecoration(
                        color: kSlateCard,
                        borderRadius: BorderRadius.circular(20),
                        border: Border.all(color: const Color(0xFF334155)),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Container(
                            width: 8,
                            height: 8,
                            decoration: BoxDecoration(color: dotColor, shape: BoxShape.circle),
                          ),
                          const SizedBox(width: 6),
                          Text(
                            statusLabel,
                            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 8),
                    Flexible(
                      child: Text(
                        'Room: ${_connectionService.roomId}',
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontSize: 12, color: Color(0xFF94A3B8)),
                      ),
                    ),
                  ],
                );
              },
            ),
            actions: [
              IconButton(
                tooltip: 'Settings',
                icon: const Icon(Icons.settings_rounded),
                onPressed: () {
                  Navigator.of(navContext).push(
                    MaterialPageRoute(
                      builder: (_) => Scaffold(
                        appBar: AppBar(title: const Text('Connection Settings')),
                        body: SettingsScreen(service: _connectionService),
                      ),
                    ),
                  );
                },
              ),
            ],
          ),
          body: IndexedStack(
            index: _selectedIndex,
            children: [
              RemoteScreen(service: _connectionService),
              MessagesScreen(service: _connectionService),
            ],
          ),
          bottomNavigationBar: NavigationBar(
            selectedIndex: _selectedIndex,
            onDestinationSelected: (idx) => setState(() => _selectedIndex = idx),
            destinations: const [
              NavigationDestination(
                icon: Icon(Icons.gamepad_outlined),
                selectedIcon: Icon(Icons.gamepad_rounded, color: kCyanAccent),
                label: 'Remote Control',
              ),
              NavigationDestination(
                icon: Icon(Icons.chat_bubble_outline_rounded),
                selectedIcon: Icon(Icons.chat_bubble_rounded, color: kCyanAccent),
                label: 'Chat & Voice',
              ),
            ],
          ),
        ),
      ),
    );
  }
}
