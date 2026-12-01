import '../api/api_client.dart';
import '../models/music_models.dart';

class MusicRepository {
  final ApiClient _apiClient;

  MusicRepository(this._apiClient);

  // Tracks
  Future<List<TrackModel>> getTracks({int skip = 0, int limit = 20, String? genre}) async {
    final data = await _apiClient.getTracks(skip: skip, limit: limit, genre: genre);
    return data.map((t) => TrackModel.fromJson(t)).toList();
  }

  Future<List<String>> getTrackGenres() async {
    final data = await _apiClient.getTrackGenres();
    return data.map((e) => e.toString()).toList();
  }

  Future<TrackModel> getTrack(String id) async {
    final data = await _apiClient.getTrack(id);
    return TrackModel.fromJson(data);
  }

  Future<void> likeTrack(String trackId) => _apiClient.likeTrack(trackId);
  Future<void> unlikeTrack(String trackId) => _apiClient.unlikeTrack(trackId);

  // Artists
  Future<List<ArtistModel>> getArtists({int skip = 0, int limit = 20}) async {
    final data = await _apiClient.getArtists(skip: skip, limit: limit);
    return data.map((a) => ArtistModel.fromJson(a)).toList();
  }

  Future<ArtistModel> getArtist(String id) async {
    final data = await _apiClient.getArtist(id);
    return ArtistModel.fromJson(data);
  }

  Future<List<TrackModel>> getArtistTracks(String artistId) async {
    final data = await _apiClient.getArtistTracks(artistId);
    return data.map((t) => TrackModel.fromJson(t)).toList();
  }

  Future<List<AlbumModel>> getArtistAlbums(String artistId) async {
    final data = await _apiClient.getArtistAlbums(artistId);
    return data.map((a) => AlbumModel.fromJson(a)).toList();
  }

  // Albums
  Future<List<AlbumModel>> getAlbums({int skip = 0, int limit = 20}) async {
    final data = await _apiClient.getAlbums(skip: skip, limit: limit);
    return data.map((a) => AlbumModel.fromJson(a)).toList();
  }

  Future<AlbumModel> getAlbum(String id) async {
    final data = await _apiClient.getAlbum(id);
    return AlbumModel.fromJson(data);
  }

  Future<List<TrackModel>> getAlbumTracks(String albumId) async {
    final data = await _apiClient.getAlbumTracks(albumId);
    return data.map((t) => TrackModel.fromJson(t)).toList();
  }

  // Playlists
  Future<List<PlaylistModel>> getPlaylists() async {
    final data = await _apiClient.getPlaylists();
    return data.map((p) => PlaylistModel.fromJson(p)).toList();
  }

  Future<List<PlaylistModel>> getFeaturedPlaylists() async {
    final data = await _apiClient.getFeaturedPlaylists();
    return data.map((p) => PlaylistModel.fromJson(p)).toList();
  }

  Future<PlaylistModel> getPlaylist(String id) async {
    final data = await _apiClient.getPlaylist(id);
    return PlaylistModel.fromJson(data);
  }

  Future<PlaylistModel> createPlaylist(String title, {String? description}) async {
    final data = await _apiClient.createPlaylist(title, description: description);
    return PlaylistModel.fromJson(data);
  }

  Future<PlaylistModel> uploadPlaylistCover(String playlistId, List<int> imageBytes, String filename) async {
    final data = await _apiClient.uploadPlaylistCover(playlistId, imageBytes, filename);
    return PlaylistModel.fromJson(data);
  }

  Future<void> addTrackToPlaylist(String playlistId, String trackId) =>
      _apiClient.addTrackToPlaylist(playlistId, trackId);

  Future<void> deletePlaylist(String id) => _apiClient.deletePlaylist(id);

  Future<void> removeTrackFromPlaylist(String playlistId, String trackId) =>
      _apiClient.removeTrackFromPlaylist(playlistId, trackId);

  Future<List<TrackModel>> getLikedTracks() async {
    final data = await _apiClient.getLikedTracks();
    return data.map((t) => TrackModel.fromJson(t)).toList();
  }

  // Search
  Future<SearchResultModel> search(String query, {String? type, bool ai = false}) async {
    final data = await _apiClient.search(query, type: type, ai: ai);
    return SearchResultModel.fromJson(data);
  }

  // Lyrics
  Future<LyricsModel> getLyrics(String trackId) async {
    final data = await _apiClient.getLyrics(trackId);
    return LyricsModel.fromJson(data);
  }

  Future<LyricsAnalysisModel> getLyricsAnalysis(String trackId) async {
    final data = await _apiClient.getLyricsAnalysis(trackId);
    return LyricsAnalysisModel.fromJson(data);
  }

  // Recognition
  Future<RecognitionResultModel> identifyAudio(List<int> audioBytes, String filename) async {
    final data = await _apiClient.identifyAudio(audioBytes, filename);
    return RecognitionResultModel.fromJson(data);
  }

  Future<RecognitionResultModel> recognizeSong({
    required List<int> audioBytes,
    required String filename,
  }) => identifyAudio(audioBytes, filename);

  // Listening
  Future<void> recordListeningEvent(String trackId, double duration) =>
      _apiClient.recordListeningEvent(trackId, duration);

  Future<List<ListeningHistoryModel>> getListeningHistory({int limit = 50}) async {
    final data = await _apiClient.getListeningHistory(limit: limit);
    return data.map((d) => ListeningHistoryModel.fromJson(d as Map<String, dynamic>)).toList();
  }

  // Stats
  Future<UserStatsModel> getUserStats({int days = 30}) async {
    final data = await _apiClient.getUserStats(days: days);
    return UserStatsModel.fromJson(data);
  }

  Future<String> chat(String message) async {
    final data = await _apiClient.chat(message);
    final answer = data['answer'];
    if (answer is String) {
      return answer;
    }
    return 'Не удалось получить ответ. Попробуйте снова.';
  }
}
