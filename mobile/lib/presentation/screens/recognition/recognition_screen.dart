import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import 'package:record/record.dart';
import 'package:path_provider/path_provider.dart';
import '../../../core/i18n/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/url_utils.dart';
import '../../../data/models/music_models.dart';
import '../../../data/repositories/music_repository.dart';
import '../../../core/di/injection.dart';
import '../../widgets/mini_player.dart';
import '../../blocs/player/player_bloc.dart';

class RecognitionScreen extends StatefulWidget {
  const RecognitionScreen({super.key});

  @override
  State<RecognitionScreen> createState() => _RecognitionScreenState();
}

class _RecognitionScreenState extends State<RecognitionScreen>
    with SingleTickerProviderStateMixin {
  late AnimationController _animController;
  final AudioRecorder _recorder = AudioRecorder();
  RecognitionState _state = RecognitionState.idle;
  RecognitionResultModel? _result;
  String? _error;
  bool _cancelRecording = false;

  @override
  void initState() {
    super.initState();
    _animController = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 2),
    );
  }

  @override
  void dispose() {
    _animController.dispose();
    _recorder.dispose();
    super.dispose();
  }

  Future<void> _startRecognition() async {
    final couldNotRecognize =
        AppStrings(Localizations.localeOf(context)).couldNotRecognize;
    if (kIsWeb) {
      if (!mounted) return;
      setState(() {
        _state = RecognitionState.notFound;
        _error = couldNotRecognize;
      });
      return;
    }

    if (!mounted) return;
    setState(() {
      _state = RecognitionState.listening;
      _result = null;
      _error = null;
      _cancelRecording = false;
    });
    _animController.repeat();

    try {
      if (!await _recorder.hasPermission()) {
        throw Exception(couldNotRecognize);
      }
      if (!mounted) return;

      final dir = await getTemporaryDirectory();
      final path =
          '${dir.path}/recognition_${DateTime.now().millisecondsSinceEpoch}.wav';

      await _recorder.start(
        const RecordConfig(
          encoder: AudioEncoder.wav,
          sampleRate: 44100,
          numChannels: 1,
          bitRate: 128000,
          // Keep music signal intact for song recognition.
          // Echo/noise cancellation may suppress playback from speakers.
          echoCancel: false,
          noiseSuppress: false,
          autoGain: false,
        ),
        path: path,
      );

      // Some devices need a moment after start before audio is actually captured.
      await Future.delayed(const Duration(milliseconds: 350));
      if (!mounted) return;

      const segment = Duration(milliseconds: 200);
      // 8 s gives the matcher more stable peaks for difficult/noisy cases.
      const totalMs = 8000;
      var elapsed = 0;
      while (elapsed < totalMs && !_cancelRecording) {
        await Future.delayed(segment);
        elapsed += segment.inMilliseconds;
        if (!mounted) return;
      }

      final recordedPath = await _recorder.stop();

      if (_cancelRecording) {
        if (!mounted) return;
        _animController.stop();
        setState(() => _state = RecognitionState.idle);
        return;
      }
      if (recordedPath == null) {
        throw Exception(couldNotRecognize);
      }
      if (!mounted) return;

      setState(() => _state = RecognitionState.processing);

      final file = File(recordedPath);
      final audioBytes = await file.readAsBytes();

      debugPrint('Recorded audio: ${audioBytes.length} bytes');

      if (audioBytes.length < 8000) {
        throw Exception(
          couldNotRecognize,
        );
      }
      if (!mounted) return;

      final result = await getIt<MusicRepository>().recognizeSong(
        audioBytes: audioBytes.toList(),
        filename: 'recording.wav',
      );

      if (!mounted) return;
      _animController.stop();
      if (result.matched && result.track != null) {
        setState(() {
          _state = RecognitionState.found;
          _result = result;
        });
      } else {
        setState(() {
          _state = RecognitionState.notFound;
          _result = result;
          _error = couldNotRecognize;
        });
      }
    } catch (e) {
      if (!mounted) return;
      _animController.stop();
      debugPrint('Recognition error: $e');
      setState(() {
        _state = RecognitionState.notFound;
        _error = e.toString().contains('matched')
            ? couldNotRecognize
            : e.toString();
      });
    } finally {
      _cancelRecording = false;
    }
  }

  @override
  Widget build(BuildContext context) {
    final resultCoverUrl = _result?.track?.coverUrl;
    final resolvedResultCover = resolveApiUrl(resultCoverUrl);
    final hasResult = _state == RecognitionState.found && _result != null;
    final circleSize = hasResult ? 120.0 : 180.0;
    final iconSize = hasResult ? 56.0 : 72.0;

    return Scaffold(
      appBar: AppBar(
        title: Text(context.t.recognizeSong),
      ),
      bottomNavigationBar: const ScaffoldBottomPlayerBar(),
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) {
            return SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(24, 16, 24, 16),
              child: ConstrainedBox(
                constraints: BoxConstraints(
                  minHeight: constraints.maxHeight - 32,
                  minWidth: constraints.maxWidth,
                ),
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  crossAxisAlignment: CrossAxisAlignment.center,
                  children: [
                    // Animated circle
                    AnimatedBuilder(
                      animation: _animController,
                      builder: (ctx, child) {
                        return Container(
                          width: circleSize,
                          height: circleSize,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            color: AppColors.primary.withValues(
                              alpha: _state == RecognitionState.listening
                                  ? 0.1 + _animController.value * 0.2
                                  : 0.1,
                            ),
                            border: Border.all(
                              color: AppColors.primary.withValues(
                                alpha: _state == RecognitionState.listening
                                    ? 0.5 + _animController.value * 0.5
                                    : 0.3,
                              ),
                              width: 3,
                            ),
                          ),
                          child: Icon(
                            _stateIcon,
                            size: iconSize,
                            color: _state == RecognitionState.found
                                ? AppColors.primary
                                : AppColors.textPrimary,
                          ),
                        );
                      },
                    ),
                    const SizedBox(height: 20),

                    Text(
                      _stateTitle(context),
                      style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                            color: AppColors.textPrimary,
                            fontWeight: FontWeight.bold,
                          ),
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 6),
                    Text(
                      _stateSubtitle(context),
                      style: const TextStyle(
                        color: AppColors.textSecondary,
                        fontSize: 15,
                      ),
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 20),

                    // Debug candidates when not found
                    if (_state == RecognitionState.notFound &&
                        _result != null &&
                        _result!.debugTop5.isNotEmpty) ...[
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: AppColors.cardBackground,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text(
                              'Debug: Top-5 кандидатов',
                              style: TextStyle(
                                color: AppColors.textSecondary,
                                fontWeight: FontWeight.bold,
                                fontSize: 13,
                              ),
                            ),
                            const SizedBox(height: 6),
                            for (final c in _result!.debugTop5)
                              Padding(
                                padding: const EdgeInsets.symmetric(vertical: 2),
                                child: Text(
                                  '${c.artist} — ${c.title}: ${(c.score * 100).toStringAsFixed(2)}%',
                                  style: TextStyle(
                                    color: c.score >= 0.06
                                        ? AppColors.primary
                                        : AppColors.textSecondary,
                                    fontSize: 12,
                                  ),
                                ),
                              ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 12),
                    ],

                    // Result
                    if (hasResult) ...[
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: AppColors.cardBackground,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Column(
                          children: [
                            Container(
                              width: 80,
                              height: 80,
                              decoration: BoxDecoration(
                                borderRadius: BorderRadius.circular(10),
                                color: AppColors.surface,
                                image: _result!.track?.coverUrl != null &&
                                        resolvedResultCover != null
                                    ? DecorationImage(
                                        image: NetworkImage(resolvedResultCover),
                                        fit: BoxFit.cover,
                                      )
                                    : null,
                              ),
                              child: resolvedResultCover == null
                                  ? const Icon(
                                      Icons.music_note_rounded,
                                      color: AppColors.primary,
                                      size: 36,
                                    )
                                  : null,
                            ),
                            const SizedBox(height: 10),
                            Text(
                              _result!.trackTitle ?? context.t.unknown,
                              style: const TextStyle(
                                color: AppColors.textPrimary,
                                fontWeight: FontWeight.bold,
                                fontSize: 17,
                              ),
                              textAlign: TextAlign.center,
                            ),
                            Text(
                              _result!.artistName ?? '',
                              style: const TextStyle(
                                color: AppColors.textSecondary,
                                fontSize: 14,
                              ),
                            ),
                            const SizedBox(height: 8),
                            Wrap(
                              spacing: 8,
                              runSpacing: 6,
                              alignment: WrapAlignment.center,
                              children: [
                                if (_result!.track?.genre != null)
                                  _MetaChip(
                                    icon: Icons.category_rounded,
                                    label: _result!.track!.genre!,
                                  ),
                                if (_result!.track != null)
                                  _MetaChip(
                                    icon: Icons.timer_rounded,
                                    label: _result!.track!.durationFormatted,
                                  ),
                                if (_result!.track?.bpm != null)
                                  _MetaChip(
                                    icon: Icons.speed_rounded,
                                    label: context.t
                                        .bpmValue(_result!.track!.bpm!.toInt()),
                                  ),
                                if (_result!.confidence > 0)
                                  _MetaChip(
                                    icon: Icons.verified_rounded,
                                    label:
                                        '${(_result!.confidence * 100).toStringAsFixed(0)}%',
                                  ),
                              ],
                            ),
                            const SizedBox(height: 12),
                            Wrap(
                              spacing: 10,
                              runSpacing: 8,
                              alignment: WrapAlignment.center,
                              children: [
                                ElevatedButton.icon(
                                  onPressed: () {
                                    if (_result!.track != null) {
                                      context.read<PlayerBloc>().add(
                                            PlayerPlayRequested(
                                              track: _result!.track!,
                                              queue: [_result!.track!],
                                            ),
                                          );
                                    }
                                  },
                                  icon: const Icon(Icons.play_arrow_rounded, size: 20),
                                  label: Text(context.t.play),
                                ),
                                OutlinedButton(
                                  onPressed: () {
                                    if (_result!.trackId != null) {
                                      context.push('/track/${_result!.trackId}');
                                    }
                                  },
                                  style: OutlinedButton.styleFrom(
                                    side: const BorderSide(color: AppColors.primary),
                                  ),
                                  child: Text(context.t.details),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    ],

                    const SizedBox(height: 16),

                    // Action button
                    if (_state == RecognitionState.idle ||
                        _state == RecognitionState.notFound ||
                        _state == RecognitionState.found)
                      SizedBox(
                        width: 200,
                        height: 48,
                        child: ElevatedButton.icon(
                          onPressed: _startRecognition,
                          icon: Icon(
                            _state == RecognitionState.idle
                                ? Icons.mic_rounded
                                : Icons.refresh_rounded,
                          ),
                          label: Text(
                            _state == RecognitionState.idle
                                ? context.t.startListening
                                : context.t.tryAgain,
                          ),
                        ),
                      ),

                    if (_state == RecognitionState.listening)
                      TextButton(
                        onPressed: () async {
                          _cancelRecording = true;
                          await _recorder.stop();
                          _animController.stop();
                          if (mounted) {
                            setState(() => _state = RecognitionState.idle);
                          }
                        },
                        child: Text(context.t.cancel),
                      ),
                  ],
                ),
              ),
            );
          },
        ),
      ),
    );
  }

  IconData get _stateIcon {
    switch (_state) {
      case RecognitionState.idle:
        return Icons.mic_rounded;
      case RecognitionState.listening:
        return Icons.graphic_eq_rounded;
      case RecognitionState.processing:
        return Icons.hourglass_top_rounded;
      case RecognitionState.found:
        return Icons.check_circle_rounded;
      case RecognitionState.notFound:
        return Icons.help_outline_rounded;
    }
  }

  String _stateTitle(BuildContext context) {
    switch (_state) {
      case RecognitionState.idle:
        return context.t.tapToRecognize;
      case RecognitionState.listening:
        return context.t.listening;
      case RecognitionState.processing:
        return context.t.analyzing;
      case RecognitionState.found:
        return context.t.songFound;
      case RecognitionState.notFound:
        return context.t.notFound;
    }
  }

  String _stateSubtitle(BuildContext context) {
    switch (_state) {
      case RecognitionState.idle:
        return context.t.playNearDevice;
      case RecognitionState.listening:
        return context.t.recordingSample;
      case RecognitionState.processing:
        return context.t.matchingFingerprint;
      case RecognitionState.found:
        return '';
      case RecognitionState.notFound:
        return _error ?? context.t.couldNotRecognize;
    }
  }
}

enum RecognitionState { idle, listening, processing, found, notFound }

class _MetaChip extends StatelessWidget {
  final IconData icon;
  final String label;

  const _MetaChip({required this.icon, required this.label});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, color: AppColors.primary, size: 14),
          const SizedBox(width: 4),
          Text(
            label,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 12,
            ),
          ),
        ],
      ),
    );
  }
}
