import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../services/connection_service.dart';

class RemoteScreen extends StatefulWidget {
  final ConnectionService service;

  const RemoteScreen({super.key, required this.service});

  @override
  State<RemoteScreen> createState() => _RemoteScreenState();
}

class _RemoteScreenState extends State<RemoteScreen> {
  final _typeController = TextEditingController();
  final _transformController = TransformationController();

  bool _screenExpanded = true;
  bool _dragLocked = false;
  bool _showKeyboardBar = false;

  // Touchpad gesture tracking
  Offset? _lastFocalPoint;
  int _maxPointersInGesture = 0;
  double _totalTravel = 0;

  @override
  void dispose() {
    _typeController.dispose();
    _transformController.dispose();
    super.dispose();
  }

  void _openFullscreenStream() {
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => _FullscreenStreamPage(service: widget.service),
      ),
    );
  }

  void _toggleDragLock() {
    setState(() => _dragLocked = !_dragLocked);
    HapticFeedback.selectionClick();
    widget.service.sendMouseClick(_dragLocked ? 'down' : 'up');
  }

  Future<void> _confirmLockPc() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Lock Laptop?'),
        content: const Text('Are you sure you want to lock your laptop remotely?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Lock'),
          ),
        ],
      ),
    );
    if (confirmed == true) {
      widget.service.sendSystemAction('lock');
    }
  }

  @override
  Widget build(BuildContext context) {
    final svc = widget.service;

    return ListenableBuilder(
      listenable: svc,
      builder: (context, _) {
        return SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(12, 4, 12, 12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Collapsible Live Screen Viewer
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(10),
                  child: Column(
                    children: [
                      Row(
                        children: [
                          const Icon(Icons.desktop_windows_rounded, size: 18, color: Color(0xFF06B6D4)),
                          const SizedBox(width: 8),
                          const Text(
                            'Live Screen',
                            style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
                          ),
                          const Spacer(),
                          IconButton(
                            visualDensity: VisualDensity.compact,
                            tooltip: _screenExpanded ? 'Collapse' : 'Expand',
                            onPressed: () => setState(() => _screenExpanded = !_screenExpanded),
                            icon: Icon(
                              _screenExpanded ? Icons.expand_less_rounded : Icons.expand_more_rounded,
                            ),
                          ),
                          IconButton(
                            visualDensity: VisualDensity.compact,
                            tooltip: 'Fullscreen',
                            onPressed: svc.latestScreenFrame != null ? _openFullscreenStream : null,
                            icon: const Icon(Icons.fullscreen_rounded),
                          ),
                          const SizedBox(width: 4),
                          FilledButton.tonalIcon(
                            onPressed: svc.isHostOnline
                                ? () => svc.setScreenStream(!svc.isStreaming)
                                : null,
                            icon: Icon(
                              svc.isStreaming ? Icons.stop_rounded : Icons.play_arrow_rounded,
                              size: 18,
                            ),
                            label: Text(svc.isStreaming ? 'Stop' : 'Stream'),
                          ),
                        ],
                      ),
                      if (_screenExpanded) ...[
                        const SizedBox(height: 8),
                        AspectRatio(
                          aspectRatio: svc.latestFrameWidth / svc.latestFrameHeight,
                          child: ClipRRect(
                            borderRadius: BorderRadius.circular(10),
                            child: Container(
                              color: const Color(0xFF020617),
                              child: svc.latestScreenFrame == null
                                  ? Center(
                                      child: Text(
                                        svc.isHostOnline
                                            ? 'Loading laptop screen...'
                                            : 'Laptop is offline',
                                        style: const TextStyle(color: Color(0xFF64748B)),
                                      ),
                                    )
                                  : LayoutBuilder(
                                      builder: (context, constraints) {
                                        Offset? doubleTapPos;
                                        return InteractiveViewer(
                                          transformationController: _transformController,
                                          minScale: 1.0,
                                          maxScale: 5.0,
                                          child: GestureDetector(
                                            onTapUp: (details) {
                                              svc.sendTapScreen(
                                                details.localPosition.dx / constraints.maxWidth,
                                                details.localPosition.dy / constraints.maxHeight,
                                              );
                                            },
                                            onDoubleTapDown: (d) => doubleTapPos = d.localPosition,
                                            onDoubleTap: () {
                                              if (doubleTapPos != null) {
                                                svc.sendTapScreen(
                                                  doubleTapPos!.dx / constraints.maxWidth,
                                                  doubleTapPos!.dy / constraints.maxHeight,
                                                  doubleTap: true,
                                                );
                                              }
                                            },
                                            child: Image.memory(
                                              svc.latestScreenFrame!,
                                              gaplessPlayback: true,
                                              fit: BoxFit.fill,
                                              width: constraints.maxWidth,
                                              height: constraints.maxHeight,
                                            ),
                                          ),
                                        );
                                      },
                                    ),
                            ),
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 10),

              // Precision Touchpad
              GestureDetector(
                onScaleStart: (details) {
                  _lastFocalPoint = details.localFocalPoint;
                  _maxPointersInGesture = details.pointerCount;
                  _totalTravel = 0;
                },
                onScaleUpdate: (details) {
                  if (details.pointerCount > _maxPointersInGesture) {
                    _maxPointersInGesture = details.pointerCount;
                  }
                  if (_lastFocalPoint == null) return;
                  final delta = details.localFocalPoint - _lastFocalPoint!;
                  _lastFocalPoint = details.localFocalPoint;
                  _totalTravel += delta.distance;

                  if (details.pointerCount >= 2) {
                    if (delta.dy.abs() > 1.5) {
                      svc.sendMouseClick('scroll', dy: -delta.dy * 0.8);
                    }
                  } else {
                    svc.sendMouseMove(delta.dx * 1.6, delta.dy * 1.6);
                  }
                },
                onScaleEnd: (_) {
                  if (_totalTravel < 8.0) {
                    HapticFeedback.lightImpact();
                    if (_maxPointersInGesture >= 2) {
                      svc.sendMouseClick('right');
                    } else if (_maxPointersInGesture == 1) {
                      svc.sendMouseClick('left');
                    }
                  }
                  _lastFocalPoint = null;
                  _maxPointersInGesture = 0;
                  _totalTravel = 0;
                },
                child: Container(
                  height: _screenExpanded ? 195 : 300,
                  decoration: BoxDecoration(
                    gradient: const LinearGradient(
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                      colors: [Color(0xFF1E293B), Color(0xFF0F172A)],
                    ),
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(
                      color: _dragLocked ? const Color(0xFF06B6D4) : const Color(0xFF334155),
                      width: _dragLocked ? 1.8 : 1.0,
                    ),
                  ),
                  child: Center(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(
                          Icons.touch_app_rounded,
                          color: _dragLocked ? const Color(0xFF06B6D4) : const Color(0xFF64748B),
                          size: 32,
                        ),
                        const SizedBox(height: 6),
                        Text(
                          _dragLocked ? 'Drag Lock Active' : 'Precision Touchpad',
                          style: TextStyle(
                            color: _dragLocked ? const Color(0xFF06B6D4) : const Color(0xFFCBD5E1),
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                        const SizedBox(height: 4),
                        const Text(
                          '1-Finger Drag: Move  •  1-Tap: Left  •  2-Tap: Right  •  2-Finger: Scroll',
                          textAlign: TextAlign.center,
                          style: TextStyle(color: Color(0xFF64748B), fontSize: 11),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 8),

              // Quick Mouse Bar: Left Click | Drag Lock | Right Click
              Row(
                children: [
                  Expanded(
                    flex: 2,
                    child: FilledButton.tonal(
                      onPressed: () {
                        HapticFeedback.lightImpact();
                        svc.sendMouseClick('left');
                      },
                      child: const Text('Left Click'),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: OutlinedButton(
                      onPressed: _toggleDragLock,
                      style: OutlinedButton.styleFrom(
                        side: BorderSide(
                          color: _dragLocked ? const Color(0xFF06B6D4) : const Color(0xFF334155),
                        ),
                        backgroundColor: _dragLocked ? const Color(0xFF0E7490).withValues(alpha: 0.3) : null,
                      ),
                      child: Text(
                        'Drag Lock',
                        style: TextStyle(
                          fontSize: 12,
                          color: _dragLocked ? const Color(0xFF22D3EE) : null,
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    flex: 2,
                    child: FilledButton.tonal(
                      onPressed: () {
                        HapticFeedback.lightImpact();
                        svc.sendMouseClick('right');
                      },
                      child: const Text('Right Click'),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),

              // Hold-to-Scroll Up / Scroll Down Buttons
              Row(
                children: [
                  Expanded(
                    child: _HoldScrollButton(
                      icon: Icons.arrow_upward_rounded,
                      label: 'Hold: Scroll Up',
                      onScrollStep: () => svc.sendMouseClick('scroll', dy: 5),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: _HoldScrollButton(
                      icon: Icons.arrow_downward_rounded,
                      label: 'Hold: Scroll Down',
                      onScrollStep: () => svc.sendMouseClick('scroll', dy: -5),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 10),

              // Shortcut Strip
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    _ShortcutChip('Esc', () => svc.sendKeyboardKey('esc')),
                    _ShortcutChip('Tab', () => svc.sendKeyboardKey('tab')),
                    _ShortcutChip('Ctrl', () => svc.sendKeyboardKey('ctrl')),
                    _ShortcutChip('Alt', () => svc.sendKeyboardKey('alt')),
                    _ShortcutChip('Win', () => svc.sendKeyboardKey('win')),
                    _ShortcutChip('Copy', () => svc.sendKeyboardKey('ctrl+c')),
                    _ShortcutChip('Paste', () => svc.sendKeyboardKey('ctrl+v')),
                    _ShortcutChip('Alt+Tab', () => svc.sendKeyboardKey('alt+tab')),
                  ],
                ),
              ),
              const SizedBox(height: 8),

              // System Controls + Toggleable Keyboard Button
              Wrap(
                spacing: 6,
                runSpacing: 6,
                alignment: WrapAlignment.spaceBetween,
                children: [
                  OutlinedButton.icon(
                    onPressed: () => svc.sendSystemAction('volume_down'),
                    icon: const Icon(Icons.volume_down_rounded, size: 17),
                    label: const Text('Vol -'),
                  ),
                  OutlinedButton.icon(
                    onPressed: () => svc.sendSystemAction('volume_up'),
                    icon: const Icon(Icons.volume_up_rounded, size: 17),
                    label: const Text('Vol +'),
                  ),
                  OutlinedButton.icon(
                    onPressed: () => svc.sendSystemAction('mute'),
                    icon: const Icon(Icons.volume_off_rounded, size: 17),
                    label: const Text('Mute'),
                  ),
                  OutlinedButton.icon(
                    onPressed: _confirmLockPc,
                    icon: const Icon(Icons.lock_rounded, size: 17),
                    label: const Text('Lock PC'),
                  ),
                  FilledButton.tonalIcon(
                    onPressed: () {
                      if (_showKeyboardBar) {
                        FocusScope.of(context).unfocus();
                      }
                      setState(() => _showKeyboardBar = !_showKeyboardBar);
                    },
                    icon: Icon(
                      _showKeyboardBar ? Icons.keyboard_hide_rounded : Icons.keyboard_rounded,
                      size: 18,
                    ),
                    label: Text(_showKeyboardBar ? 'Close KB' : 'Keyboard'),
                  ),
                ],
              ),

              // Toggleable Keyboard Bar (zero clutter when closed)
              if (_showKeyboardBar) ...[
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _typeController,
                        autofocus: true,
                        decoration: const InputDecoration(
                          hintText: 'Type text onto laptop...',
                          isDense: true,
                          border: OutlineInputBorder(),
                        ),
                        onSubmitted: (val) {
                          svc.sendKeyboardType(val);
                          _typeController.clear();
                        },
                      ),
                    ),
                    const SizedBox(width: 8),
                    FilledButton(
                      onPressed: () {
                        svc.sendKeyboardType(_typeController.text);
                        _typeController.clear();
                      },
                      child: const Text('Send'),
                    ),
                    const SizedBox(width: 4),
                    IconButton(
                      tooltip: 'Close Keyboard',
                      onPressed: () {
                        FocusScope.of(context).unfocus();
                        setState(() => _showKeyboardBar = false);
                      },
                      icon: const Icon(Icons.close_rounded),
                    ),
                  ],
                ),
              ],
            ],
          ),
        );
      },
    );
  }
}

class _HoldScrollButton extends StatefulWidget {
  final IconData icon;
  final String label;
  final VoidCallback onScrollStep;

  const _HoldScrollButton({
    required this.icon,
    required this.label,
    required this.onScrollStep,
  });

  @override
  State<_HoldScrollButton> createState() => _HoldScrollButtonState();
}

class _HoldScrollButtonState extends State<_HoldScrollButton> {
  Timer? _timer;
  bool _holding = false;

  void _startHold() {
    if (_holding) return;
    setState(() => _holding = true);
    HapticFeedback.selectionClick();
    widget.onScrollStep();
    _timer = Timer.periodic(const Duration(milliseconds: 65), (_) {
      widget.onScrollStep();
    });
  }

  void _stopHold() {
    _timer?.cancel();
    _timer = null;
    if (mounted && _holding) {
      setState(() => _holding = false);
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTapDown: (_) => _startHold(),
      onTapUp: (_) => _stopHold(),
      onTapCancel: _stopHold,
      child: Container(
        height: 40,
        decoration: BoxDecoration(
          color: _holding ? const Color(0xFF0E7490) : const Color(0xFF1E293B),
          borderRadius: BorderRadius.circular(20),
          border: Border.all(
            color: _holding ? const Color(0xFF06B6D4) : const Color(0xFF334155),
          ),
        ),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(widget.icon, size: 18, color: Colors.white),
            const SizedBox(width: 6),
            Text(
              widget.label,
              style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: Colors.white),
            ),
          ],
        ),
      ),
    );
  }
}

class _ShortcutChip extends StatelessWidget {
  final String label;
  final VoidCallback onTap;

  const _ShortcutChip(this.label, this.onTap);

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(right: 6),
      child: ActionChip(
        backgroundColor: const Color(0xFF1E293B),
        side: const BorderSide(color: Color(0xFF334155)),
        label: Text(label, style: const TextStyle(fontSize: 12)),
        onPressed: onTap,
      ),
    );
  }
}

class _FullscreenStreamPage extends StatefulWidget {
  final ConnectionService service;

  const _FullscreenStreamPage({required this.service});

  @override
  State<_FullscreenStreamPage> createState() => _FullscreenStreamPageState();
}

class _FullscreenStreamPageState extends State<_FullscreenStreamPage> {
  final _typeCtrl = TextEditingController();
  bool _showMousePad = false;
  bool _showKeyboard = false;
  Offset? _lastFocal;
  int _maxPointers = 0;
  double _travel = 0;

  @override
  void dispose() {
    _typeCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final svc = widget.service;

    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black87,
        title: const Text('Live Screen'),
        actions: [
          IconButton(
            tooltip: 'Mouse / Touchpad',
            icon: Icon(
              Icons.mouse_rounded,
              color: _showMousePad ? const Color(0xFF06B6D4) : Colors.white,
            ),
            onPressed: () => setState(() => _showMousePad = !_showMousePad),
          ),
          IconButton(
            tooltip: 'Keyboard',
            icon: Icon(
              _showKeyboard ? Icons.keyboard_hide_rounded : Icons.keyboard_rounded,
              color: _showKeyboard ? const Color(0xFF06B6D4) : Colors.white,
            ),
            onPressed: () {
              if (_showKeyboard) FocusScope.of(context).unfocus();
              setState(() => _showKeyboard = !_showKeyboard);
            },
          ),
        ],
      ),
      body: Column(
        children: [
          Expanded(
            child: ListenableBuilder(
              listenable: svc,
              builder: (context, _) {
                final frame = svc.latestScreenFrame;
                if (frame == null) {
                  return const Center(child: Text('Waiting for frame...'));
                }
                return Center(
                  child: AspectRatio(
                    aspectRatio: svc.latestFrameWidth / svc.latestFrameHeight,
                    child: LayoutBuilder(
                      builder: (context, constraints) {
                        Offset? doubleTapPos;
                        return InteractiveViewer(
                          minScale: 1.0,
                          maxScale: 6.0,
                          child: GestureDetector(
                            onTapUp: (details) {
                              svc.sendTapScreen(
                                details.localPosition.dx / constraints.maxWidth,
                                details.localPosition.dy / constraints.maxHeight,
                              );
                            },
                            onDoubleTapDown: (d) => doubleTapPos = d.localPosition,
                            onDoubleTap: () {
                              if (doubleTapPos != null) {
                                svc.sendTapScreen(
                                  doubleTapPos!.dx / constraints.maxWidth,
                                  doubleTapPos!.dy / constraints.maxHeight,
                                  doubleTap: true,
                                );
                              }
                            },
                            child: Image.memory(
                              frame,
                              gaplessPlayback: true,
                              fit: BoxFit.fill,
                              width: constraints.maxWidth,
                              height: constraints.maxHeight,
                            ),
                          ),
                        );
                      },
                    ),
                  ),
                );
              },
            ),
          ),
          if (_showMousePad)
            Container(
              color: const Color(0xFF0F172A),
              padding: const EdgeInsets.fromLTRB(10, 8, 10, 8),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  GestureDetector(
                    onScaleStart: (d) {
                      _lastFocal = d.localFocalPoint;
                      _maxPointers = d.pointerCount;
                      _travel = 0;
                    },
                    onScaleUpdate: (d) {
                      if (d.pointerCount > _maxPointers) _maxPointers = d.pointerCount;
                      if (_lastFocal == null) return;
                      final delta = d.localFocalPoint - _lastFocal!;
                      _lastFocal = d.localFocalPoint;
                      _travel += delta.distance;
                      if (d.pointerCount >= 2) {
                        if (delta.dy.abs() > 1.5) {
                          svc.sendMouseClick('scroll', dy: -delta.dy * 0.8);
                        }
                      } else {
                        svc.sendMouseMove(delta.dx * 1.6, delta.dy * 1.6);
                      }
                    },
                    onScaleEnd: (_) {
                      if (_travel < 8.0) {
                        svc.sendMouseClick(_maxPointers >= 2 ? 'right' : 'left');
                      }
                      _lastFocal = null;
                      _maxPointers = 0;
                      _travel = 0;
                    },
                    child: Container(
                      height: 110,
                      width: double.infinity,
                      decoration: BoxDecoration(
                        color: const Color(0xFF1E293B),
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: const Color(0xFF334155)),
                      ),
                      child: const Center(
                        child: Text(
                          'Touchpad (Drag to move • Tap to click)',
                          style: TextStyle(color: Color(0xFF94A3B8), fontSize: 12),
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Row(
                    children: [
                      Expanded(
                        child: FilledButton.tonal(
                          onPressed: () => svc.sendMouseClick('left'),
                          child: const Text('Left'),
                        ),
                      ),
                      const SizedBox(width: 6),
                      Expanded(
                        child: FilledButton.tonal(
                          onPressed: () => svc.sendMouseClick('right'),
                          child: const Text('Right'),
                        ),
                      ),
                      const SizedBox(width: 6),
                      Expanded(
                        child: _HoldScrollButton(
                          icon: Icons.arrow_upward_rounded,
                          label: 'Up',
                          onScrollStep: () => svc.sendMouseClick('scroll', dy: 5),
                        ),
                      ),
                      const SizedBox(width: 6),
                      Expanded(
                        child: _HoldScrollButton(
                          icon: Icons.arrow_downward_rounded,
                          label: 'Down',
                          onScrollStep: () => svc.sendMouseClick('scroll', dy: -5),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          if (_showKeyboard)
            Container(
              color: const Color(0xFF0F172A),
              padding: const EdgeInsets.fromLTRB(10, 8, 10, 10),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: [
                        _ShortcutChip('Esc', () => svc.sendKeyboardKey('esc')),
                        _ShortcutChip('Tab', () => svc.sendKeyboardKey('tab')),
                        _ShortcutChip('Enter', () => svc.sendKeyboardKey('enter')),
                        _ShortcutChip('Bksp', () => svc.sendKeyboardKey('backspace')),
                        _ShortcutChip('Copy', () => svc.sendKeyboardKey('ctrl+c')),
                        _ShortcutChip('Paste', () => svc.sendKeyboardKey('ctrl+v')),
                        _ShortcutChip('Alt+Tab', () => svc.sendKeyboardKey('alt+tab')),
                      ],
                    ),
                  ),
                  const SizedBox(height: 6),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _typeCtrl,
                          autofocus: true,
                          decoration: const InputDecoration(
                            hintText: 'Type onto laptop...',
                            isDense: true,
                            border: OutlineInputBorder(),
                          ),
                          onSubmitted: (val) {
                            svc.sendKeyboardType(val);
                            _typeCtrl.clear();
                          },
                        ),
                      ),
                      const SizedBox(width: 6),
                      FilledButton(
                        onPressed: () {
                          svc.sendKeyboardType(_typeCtrl.text);
                          _typeCtrl.clear();
                        },
                        child: const Text('Send'),
                      ),
                      IconButton(
                        tooltip: 'Close Keyboard',
                        onPressed: () {
                          FocusScope.of(context).unfocus();
                          setState(() => _showKeyboard = false);
                        },
                        icon: const Icon(Icons.close_rounded),
                      ),
                    ],
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}
