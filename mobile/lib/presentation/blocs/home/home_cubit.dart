import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:equatable/equatable.dart';
import '../../../data/models/music_models.dart';
import '../../../data/repositories/recommendation_repository.dart';
import '../../../data/repositories/music_repository.dart';

// State
class HomeState extends Equatable {
  final List<TrackModel> recommendations;
  final List<TrackModel> waveTracks;
  final List<TrackModel> recentTracks;
  final List<TrackModel> moodTracks;
  final String selectedMood;
  final bool isLoading;
  final String? error;

  const HomeState({
    this.recommendations = const [],
    this.waveTracks = const [],
    this.recentTracks = const [],
    this.moodTracks = const [],
    this.selectedMood = 'happy',
    this.isLoading = true,
    this.error,
  });

  HomeState copyWith({
    List<TrackModel>? recommendations,
    List<TrackModel>? waveTracks,
    List<TrackModel>? recentTracks,
    List<TrackModel>? moodTracks,
    String? selectedMood,
    bool? isLoading,
    String? error,
  }) {
    return HomeState(
      recommendations: recommendations ?? this.recommendations,
      waveTracks: waveTracks ?? this.waveTracks,
      recentTracks: recentTracks ?? this.recentTracks,
      moodTracks: moodTracks ?? this.moodTracks,
      selectedMood: selectedMood ?? this.selectedMood,
      isLoading: isLoading ?? this.isLoading,
      error: error,
    );
  }

  @override
  List<Object?> get props => [
        recommendations,
        waveTracks,
        recentTracks,
        moodTracks,
        selectedMood,
        isLoading,
        error,
      ];
}

// Cubit
class HomeCubit extends Cubit<HomeState> {
  final RecommendationRepository _recRepository;
  final MusicRepository _musicRepository;

  HomeCubit(this._recRepository, this._musicRepository)
      : super(const HomeState());

  Future<void> loadHome() async {
    emit(state.copyWith(isLoading: true, error: null));

    var recommendations = <TrackModel>[];
    var waveTracks = <TrackModel>[];
    var recentTracks = <TrackModel>[];
    var moodTracks = <TrackModel>[];

    try {
      final rec = await _recRepository.getRecommendations(limit: 20);
      recommendations = rec.tracks;
    } catch (_) {}
    try {
      final wave = await _recRepository.getWaveRecommendations(limit: 30);
      waveTracks = wave.tracks;
    } catch (_) {}
    try {
      recentTracks = await _musicRepository.getTracks(limit: 10);
    } catch (_) {}
    try {
      final mood = await _recRepository.getMoodRecommendations(
        state.selectedMood,
        limit: 10,
      );
      moodTracks = mood.tracks;
    } catch (_) {}

    final allEmpty = recommendations.isEmpty &&
        waveTracks.isEmpty &&
        recentTracks.isEmpty &&
        moodTracks.isEmpty;

    emit(
      state.copyWith(
        recommendations: recommendations,
        waveTracks: waveTracks,
        recentTracks: recentTracks,
        moodTracks: moodTracks,
        isLoading: false,
        error: allEmpty ? 'Failed to load. Pull to refresh.' : null,
      ),
    );
  }

  Future<void> changeMood(String mood) async {
    emit(state.copyWith(selectedMood: mood));
    try {
      final moodResult = await _recRepository.getMoodRecommendations(
        mood,
        limit: 10,
      );
      final waveResult = await _recRepository.getWaveRecommendations(limit: 30);
      // Make "My Wave" react to tuning action using mood-oriented set.
      emit(
        state.copyWith(
          moodTracks: moodResult.tracks,
          waveTracks: moodResult.tracks.isNotEmpty
              ? moodResult.tracks
              : waveResult.tracks,
        ),
      );
    } catch (_) {}
  }
}
