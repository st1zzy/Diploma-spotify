import 'dart:async';
import 'dart:math';

import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:equatable/equatable.dart';
import 'package:just_audio/just_audio.dart';
import '../../../data/models/music_models.dart';
import '../../../data/repositories/music_repository.dart';
import '../../../core/constants/api_constants.dart';

// Events
abstract class PlayerEvent extends Equatable {
  @override
  List<Object?> get props => [];
}

class PlayerPlayTrack extends PlayerEvent {
  final TrackModel track;
  final List<TrackModel>? queue;

  PlayerPlayTrack({required this.track, this.queue});

  @override
  List<Object?> get props => [track.id];
}

class PlayerTogglePlay extends PlayerEvent {}

class PlayerNext extends PlayerEvent {}

class PlayerPrevious extends PlayerEvent {}

class PlayerSeek extends PlayerEvent {
  final Duration position;
  PlayerSeek(this.position);
  @override
  List<Object?> get props => [position];
}

class PlayerStop extends PlayerEvent {}

class PlayerQueueAddNext extends PlayerEvent {
  final TrackModel track;
  PlayerQueueAddNext(this.track);
  @override
  List<Object?> get props => [track.id];
}

class PlayerQueueAddToEnd extends PlayerEvent {
  final TrackModel track;
  PlayerQueueAddToEnd(this.track);
  @override
  List<Object?> get props => [track.id];
}

class PlayerQueueRemove extends PlayerEvent {
  final String trackId;
  PlayerQueueRemove(this.trackId);
  @override
  List<Object?> get props => [trackId];
}

class PlayerQueueMove extends PlayerEvent {
  final int fromIndex;
  final int toIndex;
  PlayerQueueMove({required this.fromIndex, required this.toIndex});
  @override
  List<Object?> get props => [fromIndex, toIndex];
}

class PlayerSmartShuffleRequested extends PlayerEvent {}
class PlayerShuffleToggled extends PlayerEvent {}

class _PlayerPositionChanged extends PlayerEvent {
  final Duration position;
  _PlayerPositionChanged(this.position);
  @override
  List<Object?> get props => [position];
}

class _PlayerCompleted extends PlayerEvent {}

/// Sync UI with [AudioPlayer.playing] (headset / OS / internal changes).
class _PlayerSyncFromAudio extends PlayerEvent {}

// Event aliases for convenient screen usage
class PlayerPlayRequested extends PlayerPlayTrack {
  PlayerPlayRequested({required super.track, super.queue});
}

class PlayerPauseRequested extends PlayerTogglePlay {}

class PlayerResumeRequested extends PlayerTogglePlay {}

class PlayerNextRequested extends PlayerNext {}

class PlayerPreviousRequested extends PlayerPrevious {}

class PlayerSeekRequested extends PlayerSeek {
  PlayerSeekRequested(super.position);
}

// States
abstract class PlayerState extends Equatable {
  @override
  List<Object?> get props => [];
}

class PlayerIdle extends PlayerState {}

class PlayerPlaying extends PlayerState {
  final TrackModel track;
  final Duration position;
  final Duration duration;
  final List<TrackModel> queue;
  final int currentIndex;
  final bool isShuffleEnabled;

  PlayerPlaying({
    required this.track,
    this.position = Duration.zero,
    this.duration = Duration.zero,
    this.queue = const [],
    this.currentIndex = 0,
    this.isShuffleEnabled = false,
  });

  @override
  List<Object?> get props => [
        track.id,
        position,
        duration,
        currentIndex,
        isShuffleEnabled,
        queue.length,
        Object.hashAll(queue.map((track) => track.id)),
      ];

  PlayerPlaying copyWith({
    TrackModel? track,
    Duration? position,
    Duration? duration,
    List<TrackModel>? queue,
    int? currentIndex,
    bool? isShuffleEnabled,
  }) {
    return PlayerPlaying(
      track: track ?? this.track,
      position: position ?? this.position,
      duration: duration ?? this.duration,
      queue: queue ?? this.queue,
      currentIndex: currentIndex ?? this.currentIndex,
      isShuffleEnabled: isShuffleEnabled ?? this.isShuffleEnabled,
    );
  }

  double get progress {
    if (duration.inMilliseconds == 0) return 0;
    return position.inMilliseconds / duration.inMilliseconds;
  }
}

class PlayerPaused extends PlayerState {
  final TrackModel track;
  final Duration position;
  final Duration duration;
  final List<TrackModel> queue;
  final int currentIndex;
  final bool isShuffleEnabled;

  PlayerPaused({
    required this.track,
    this.position = Duration.zero,
    this.duration = Duration.zero,
    this.queue = const [],
    this.currentIndex = 0,
    this.isShuffleEnabled = false,
  });

  @override
  List<Object?> get props => [
        track.id,
        position,
        duration,
        currentIndex,
        isShuffleEnabled,
        queue.length,
        Object.hashAll(queue.map((track) => track.id)),
      ];
}

class PlayerLoading extends PlayerState {
  final TrackModel track;
  PlayerLoading(this.track);
  @override
  List<Object?> get props => [track.id];
}

class PlayerError extends PlayerState {
  final String message;
  PlayerError(this.message);
  @override
  List<Object?> get props => [message];
}

// Convenience extension on PlayerState for screen usage
extension PlayerStateX on PlayerState {
  TrackModel? get currentTrack {
    if (this is PlayerPlaying) return (this as PlayerPlaying).track;
    if (this is PlayerPaused) return (this as PlayerPaused).track;
    if (this is PlayerLoading) return (this as PlayerLoading).track;
    return null;
  }

  /// True while audio is playing or the track is starting (buffering).
  /// Matches Spotify-style controls: never show "play" during load if user hit play.
  bool get isPlaying => this is PlayerPlaying || this is PlayerLoading;

  Duration get position {
    if (this is PlayerPlaying) return (this as PlayerPlaying).position;
    if (this is PlayerPaused) return (this as PlayerPaused).position;
    return Duration.zero;
  }

  Duration get duration {
    if (this is PlayerPlaying) return (this as PlayerPlaying).duration;
    if (this is PlayerPaused) return (this as PlayerPaused).duration;
    return Duration.zero;
  }

  List<TrackModel> get queue {
    if (this is PlayerPlaying) return (this as PlayerPlaying).queue;
    if (this is PlayerPaused) return (this as PlayerPaused).queue;
    return const [];
  }

  int get currentIndex {
    if (this is PlayerPlaying) return (this as PlayerPlaying).currentIndex;
    if (this is PlayerPaused) return (this as PlayerPaused).currentIndex;
    return 0;
  }

  bool get isShuffleEnabled {
    if (this is PlayerPlaying) return (this as PlayerPlaying).isShuffleEnabled;
    if (this is PlayerPaused) return (this as PlayerPaused).isShuffleEnabled;
    return false;
  }
}

// Bloc
class PlayerBloc extends Bloc<PlayerEvent, PlayerState> {
  final AudioPlayer _audioPlayer = AudioPlayer();
  final MusicRepository? _musicRepository;
  TrackModel? _currentTrack;
  List<TrackModel> _queue = [];
  int _currentIndex = 0;
  bool _listeningEventSentForCurrentTrack = false;

  /// True after play() until user pauses/stops. Avoids UI "paused" while engine is buffering.
  bool _expectPlayback = false;
  bool _shuffleEnabled = false;
  StreamSubscription<Duration>? _positionSubscription;
  StreamSubscription<dynamic>? _playerStateSubscription;
  StreamSubscription<bool>? _playingSubscription;
  DateTime? _lastProgressEmitAt;

  PlayerBloc({MusicRepository? musicRepository})
      : _musicRepository = musicRepository,
        super(PlayerIdle()) {
    on<PlayerPlayTrack>(_onPlayTrack);
    on<PlayerTogglePlay>(_onTogglePlay);
    on<PlayerNext>(_onNext);
    on<PlayerPrevious>(_onPrevious);
    on<PlayerSeek>(_onSeek);
    on<PlayerStop>(_onStop);
    on<PlayerQueueAddNext>(_onQueueAddNext);
    on<PlayerQueueAddToEnd>(_onQueueAddToEnd);
    on<PlayerQueueRemove>(_onQueueRemove);
    on<PlayerQueueMove>(_onQueueMove);
    on<PlayerSmartShuffleRequested>(_onSmartShuffle);
    on<PlayerShuffleToggled>(_onShuffleToggled);
    on<_PlayerPositionChanged>(_onPositionChanged);
    on<_PlayerCompleted>(_onCompleted);
    on<_PlayerSyncFromAudio>(_onSyncFromAudio);

    _positionSubscription = _audioPlayer.positionStream.listen((position) {
      add(_PlayerPositionChanged(position));
    });

    _playerStateSubscription =
        _audioPlayer.playerStateStream.listen((playerState) {
      if (playerState.processingState == ProcessingState.completed) {
        add(_PlayerCompleted());
      }
    });

    _playingSubscription = _audioPlayer.playingStream.listen((_) {
      add(_PlayerSyncFromAudio());
    });
  }

  /// Single source of truth from [AudioPlayer] (fixes play/pause UI desync).
  void _emitPlaybackState(Emitter<PlayerState> emit) {
    if (_currentTrack == null) return;

    final pos = _audioPlayer.position;
    final dur = _audioPlayer.duration ?? Duration.zero;
    final ps = _audioPlayer.processingState;
    final enginePlaying = _audioPlayer.playing;

    // After play(), some devices report playing=false while loading/buffering.
    final bool showAsPlaying = enginePlaying ||
        (_expectPlayback &&
            !enginePlaying &&
            (ps == ProcessingState.loading || ps == ProcessingState.buffering));

    if (showAsPlaying) {
      emit(
        PlayerPlaying(
          track: _currentTrack!,
          position: pos,
          duration: dur,
          queue: _queue,
          currentIndex: _currentIndex,
          isShuffleEnabled: _shuffleEnabled,
        ),
      );
    } else {
      emit(
        PlayerPaused(
          track: _currentTrack!,
          position: pos,
          duration: dur,
          queue: _queue,
          currentIndex: _currentIndex,
          isShuffleEnabled: _shuffleEnabled,
        ),
      );
    }
  }

  /// Wait until the engine reports playing (first chunk / after track switch).
  Future<void> _waitUntilEnginePlaying() async {
    for (var i = 0; i < 100; i++) {
      if (_audioPlayer.playing) return;
      if (_audioPlayer.processingState == ProcessingState.completed) return;
      await Future<void>.delayed(const Duration(milliseconds: 20));
    }
  }

  Future<void> _onSyncFromAudio(
    _PlayerSyncFromAudio event,
    Emitter<PlayerState> emit,
  ) async {
    if (_currentTrack == null) return;
    if (state is PlayerLoading) return;
    _emitPlaybackState(emit);
  }

  Future<void> _onPlayTrack(
    PlayerPlayTrack event,
    Emitter<PlayerState> emit,
  ) async {
    if (_currentTrack != null && _currentTrack!.id != event.track.id) {
      await _recordListeningEvent(force: true);
    }

    emit(PlayerLoading(event.track));

    final trackChanged = _currentTrack?.id != event.track.id;
    _currentTrack = event.track;
    if (trackChanged) {
      _listeningEventSentForCurrentTrack = false;
    }
    if (event.queue != null) {
      _queue = List<TrackModel>.from(event.queue!);
      _currentIndex = _queue.indexWhere((t) => t.id == event.track.id);
      if (_currentIndex < 0) _currentIndex = 0;
    }

    try {
      _expectPlayback = true;
      final audioUrl = '${ApiConstants.baseUrl}${event.track.streamUrl}';
      await _audioPlayer.setUrl(audioUrl);
      await _audioPlayer.play();
      await _waitUntilEnginePlaying();
      _emitPlaybackState(emit);
    } catch (e) {
      _expectPlayback = false;
      emit(PlayerError('Failed to play track: ${e.toString()}'));
    }
  }

  Future<void> _onTogglePlay(
    PlayerTogglePlay event,
    Emitter<PlayerState> emit,
  ) async {
    if (_currentTrack == null) return;

    try {
      // Pause also while loading / buffering so the user can cancel startup.
      final shouldPause = state is PlayerPlaying ||
          state is PlayerLoading ||
          _audioPlayer.playing;
      if (shouldPause) {
        _expectPlayback = false;
        await _audioPlayer.pause();
        await _recordListeningEvent(force: true);
      } else {
        _expectPlayback = true;
        await _audioPlayer.play();
        await _waitUntilEnginePlaying();
      }
      _emitPlaybackState(emit);
    } catch (e) {
      emit(PlayerError('Playback error: ${e.toString()}'));
    }
  }

  Future<void> _onNext(PlayerNext event, Emitter<PlayerState> emit) async {
    await _playNext();
  }

  Future<void> _onPrevious(
    PlayerPrevious event,
    Emitter<PlayerState> emit,
  ) async {
    if (_currentIndex > 0 && _queue.isNotEmpty) {
      await _recordListeningEvent(force: true);
      _currentIndex--;
      add(PlayerPlayTrack(track: _queue[_currentIndex], queue: _queue));
    } else {
      await _audioPlayer.seek(Duration.zero);
      if (_currentTrack != null) {
        _emitPlaybackState(emit);
      }
    }
  }

  Future<void> _onSeek(PlayerSeek event, Emitter<PlayerState> emit) async {
    await _audioPlayer.seek(event.position);
    if (_currentTrack != null) {
      _emitPlaybackState(emit);
    }
  }

  Future<void> _onStop(PlayerStop event, Emitter<PlayerState> emit) async {
    await _recordListeningEvent(force: true);
    _expectPlayback = false;
    await _audioPlayer.stop();
    _currentTrack = null;
    _queue = [];
    _listeningEventSentForCurrentTrack = false;
    emit(PlayerIdle());
  }

  Future<void> _onQueueAddNext(
    PlayerQueueAddNext event,
    Emitter<PlayerState> emit,
  ) async {
    if (_queue.isEmpty) {
      _queue = [event.track];
      _currentIndex = 0;
      if (_currentTrack == null) {
        add(PlayerPlayTrack(track: event.track, queue: _queue));
        return;
      }
    } else {
      final insertIndex = min(_currentIndex + 1, _queue.length);
      _queue.insert(insertIndex, event.track);
    }
    if (_currentTrack != null) {
      _emitPlaybackState(emit);
    }
  }

  Future<void> _onQueueAddToEnd(
    PlayerQueueAddToEnd event,
    Emitter<PlayerState> emit,
  ) async {
    _queue.add(event.track);
    if (_queue.length == 1 && _currentTrack == null) {
      _currentIndex = 0;
      add(PlayerPlayTrack(track: event.track, queue: _queue));
      return;
    }
    if (_currentTrack != null) {
      _emitPlaybackState(emit);
    }
  }

  Future<void> _onQueueRemove(
    PlayerQueueRemove event,
    Emitter<PlayerState> emit,
  ) async {
    final removeIndex = _queue.indexWhere((track) => track.id == event.trackId);
    if (removeIndex < 0) return;

    final removedCurrent = removeIndex == _currentIndex;
    _queue.removeAt(removeIndex);

    if (_queue.isEmpty) {
      add(PlayerStop());
      return;
    }

    if (removeIndex < _currentIndex) {
      _currentIndex--;
    } else if (removedCurrent) {
      _currentIndex = min(_currentIndex, _queue.length - 1);
      add(PlayerPlayTrack(track: _queue[_currentIndex], queue: _queue));
      return;
    }

    if (_currentTrack != null) {
      _emitPlaybackState(emit);
    }
  }

  Future<void> _onQueueMove(
    PlayerQueueMove event,
    Emitter<PlayerState> emit,
  ) async {
    if (_queue.isEmpty) return;
    if (event.fromIndex < 0 || event.fromIndex >= _queue.length) return;
    if (event.toIndex < 0 || event.toIndex >= _queue.length) return;
    if (event.fromIndex == event.toIndex) return;

    final moved = _queue.removeAt(event.fromIndex);
    _queue.insert(event.toIndex, moved);

    if (_currentIndex == event.fromIndex) {
      _currentIndex = event.toIndex;
    } else if (event.fromIndex < _currentIndex &&
        event.toIndex >= _currentIndex) {
      _currentIndex--;
    } else if (event.fromIndex > _currentIndex &&
        event.toIndex <= _currentIndex) {
      _currentIndex++;
    }

    if (_currentTrack != null) {
      _emitPlaybackState(emit);
    }
  }

  Future<void> _onSmartShuffle(
    PlayerSmartShuffleRequested event,
    Emitter<PlayerState> emit,
  ) async {
    if (_queue.length <= 1) return;
    final before = List<TrackModel>.from(_queue);
    _queue = _smartShuffleQueue(_queue, _currentIndex);
    if (_hasSameOrder(before, _queue)) {
      _queue = _fallbackShuffle(before, _currentIndex);
    }
    if (_currentTrack != null) {
      _currentIndex =
          _queue.indexWhere((track) => track.id == _currentTrack!.id);
      if (_currentIndex < 0) _currentIndex = 0;
      _emitPlaybackState(emit);
    }
  }

  Future<void> _onShuffleToggled(
    PlayerShuffleToggled event,
    Emitter<PlayerState> emit,
  ) async {
    _shuffleEnabled = !_shuffleEnabled;
    if (_shuffleEnabled && _queue.length > 1) {
      final before = List<TrackModel>.from(_queue);
      _queue = _smartShuffleQueue(_queue, _currentIndex);
      if (_hasSameOrder(before, _queue)) {
        _queue = _fallbackShuffle(before, _currentIndex);
      }
      if (_currentTrack != null) {
        _currentIndex =
            _queue.indexWhere((track) => track.id == _currentTrack!.id);
        if (_currentIndex < 0) _currentIndex = 0;
      }
    }
    if (_currentTrack != null) {
      _emitPlaybackState(emit);
    }
  }

  Future<void> _onPositionChanged(
    _PlayerPositionChanged event,
    Emitter<PlayerState> emit,
  ) async {
    if (_currentTrack == null) return;
    // Trust the engine: if not playing, do not keep emitting "playing" UI.
    if (!_audioPlayer.playing) return;
    if (state is! PlayerPlaying) return;

    final now = DateTime.now();
    if (_lastProgressEmitAt != null &&
        now.difference(_lastProgressEmitAt!) <
            const Duration(milliseconds: 300)) {
      return;
    }
    _lastProgressEmitAt = now;

    emit(
      PlayerPlaying(
        track: _currentTrack!,
        position: event.position,
        duration: _audioPlayer.duration ?? Duration.zero,
        queue: _queue,
        currentIndex: _currentIndex,
        isShuffleEnabled: _shuffleEnabled,
      ),
    );
    await _recordListeningEvent();
  }

  Future<void> _onCompleted(
    _PlayerCompleted event,
    Emitter<PlayerState> emit,
  ) async {
    await _recordListeningEvent(force: true);
    await _playNext();
  }

  Future<void> _playNext() async {
    if (_currentIndex < _queue.length - 1) {
      await _recordListeningEvent(force: true);
      _currentIndex++;
      add(PlayerPlayTrack(track: _queue[_currentIndex], queue: _queue));
    }
  }

  Future<void> _recordListeningEvent({bool force = false}) async {
    if (_musicRepository == null || _currentTrack == null) return;

    final seconds = _audioPlayer.position.inSeconds.toDouble();
    if (seconds <= 0) return;

    final threshold = force ? 5.0 : 20.0;
    if (seconds < threshold) return;
    if (_listeningEventSentForCurrentTrack) return;

    _listeningEventSentForCurrentTrack = true;
    try {
      await _musicRepository.recordListeningEvent(_currentTrack!.id, seconds);
    } catch (_) {
      // Allow retry on next checkpoint if network fails.
      _listeningEventSentForCurrentTrack = false;
    }
  }

  List<TrackModel> _smartShuffleQueue(
    List<TrackModel> queue,
    int currentIndex,
  ) {
    final random = Random();
    if (queue.length <= 2) {
      return List<TrackModel>.from(queue);
    }

    final normalizedIndex = currentIndex.clamp(0, queue.length - 1);
    final current = queue[normalizedIndex];
    final rest = List<TrackModel>.from(queue)..removeAt(normalizedIndex);

    final byArtist = <String, List<TrackModel>>{};
    for (final track in rest) {
      final key = track.artistId.isEmpty ? '_unknown' : track.artistId;
      byArtist.putIfAbsent(key, () => <TrackModel>[]).add(track);
    }
    for (final tracks in byArtist.values) {
      tracks.shuffle(random);
    }

    final result = <TrackModel>[current];
    var lastArtist = current.artistId;

    while (result.length < queue.length) {
      String? selectedArtist;
      for (final entry in byArtist.entries) {
        if (entry.value.isEmpty) continue;
        if (entry.key != lastArtist) {
          selectedArtist = entry.key;
          break;
        }
      }
      selectedArtist ??=
          byArtist.entries.firstWhere((entry) => entry.value.isNotEmpty).key;

      final nextTrack = byArtist[selectedArtist]!.removeAt(0);
      result.add(nextTrack);
      lastArtist = nextTrack.artistId;
    }

    return result;
  }

  bool _hasSameOrder(List<TrackModel> a, List<TrackModel> b) {
    if (a.length != b.length) return false;
    for (var i = 0; i < a.length; i++) {
      if (a[i].id != b[i].id) return false;
    }
    return true;
  }

  List<TrackModel> _fallbackShuffle(List<TrackModel> queue, int currentIndex) {
    if (queue.length <= 1) return List<TrackModel>.from(queue);
    final random = Random();
    final normalizedIndex = currentIndex.clamp(0, queue.length - 1);
    final current = queue[normalizedIndex];
    final rest = List<TrackModel>.from(queue)..removeAt(normalizedIndex);

    for (var i = 0; i < 5; i++) {
      rest.shuffle(random);
      final candidate = <TrackModel>[current, ...rest];
      if (!_hasSameOrder(queue, candidate)) {
        return candidate;
      }
    }
    return <TrackModel>[current, ...rest.reversed];
  }

  @override
  Future<void> close() async {
    await _positionSubscription?.cancel();
    await _playerStateSubscription?.cancel();
    await _playingSubscription?.cancel();
    await _audioPlayer.dispose();
    return super.close();
  }
}
