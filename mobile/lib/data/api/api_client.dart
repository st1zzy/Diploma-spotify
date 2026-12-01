import 'package:dio/dio.dart';
import 'package:http_parser/http_parser.dart';
import '../../core/constants/api_constants.dart';

class ApiClient {
  final Dio _dio;

  ApiClient(this._dio);

  // ==================== AUTH ====================

  Future<Map<String, dynamic>> register(String email, String username, String password) async {
    final response = await _dio.post(ApiConstants.register, data: {
      'email': email,
      'username': username,
      'password': password,
    },);
    return response.data;
  }

  Future<Map<String, dynamic>> login(String email, String password) async {
    final response = await _dio.post(ApiConstants.login, data: {
      'email': email,
      'password': password,
    },);
    return response.data;
  }

  Future<Map<String, dynamic>> refreshToken(String refreshToken) async {
    final response = await _dio.post(ApiConstants.refresh, data: {
      'refresh_token': refreshToken,
    },);
    return response.data;
  }

  Future<Map<String, dynamic>> getMe() async {
    final response = await _dio.get(ApiConstants.me);
    return response.data;
  }

  Future<Map<String, dynamic>> uploadAvatar(List<int> imageBytes, String filename) async {
    final formData = FormData.fromMap({
      'file': MultipartFile.fromBytes(
        imageBytes,
        filename: filename,
        contentType: MediaType('image', _imageSubtype(filename)),
      ),
    });
    final response = await _dio.post(ApiConstants.uploadAvatar, data: formData);
    return response.data;
  }

  // ==================== TRACKS ====================

  Future<List<dynamic>> getTracks({int skip = 0, int limit = 20, String? genre}) async {
    final response = await _dio.get(ApiConstants.tracks, queryParameters: {
      'skip': skip,
      'limit': limit,
      if (genre != null) 'genre': genre,
    },);
    return response.data;
  }

  Future<List<dynamic>> getTrackGenres() async {
    final response = await _dio.get(ApiConstants.tracksGenres);
    return response.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> getTrack(String id) async {
    final response = await _dio.get('${ApiConstants.tracks}/$id');
    return response.data;
  }

  Future<void> likeTrack(String trackId) async {
    await _dio.post('${ApiConstants.tracks}/$trackId/like');
  }

  Future<void> unlikeTrack(String trackId) async {
    await _dio.delete('${ApiConstants.tracks}/$trackId/like');
  }

  // ==================== ARTISTS ====================

  Future<List<dynamic>> getArtists({int skip = 0, int limit = 20}) async {
    final response = await _dio.get(ApiConstants.artists, queryParameters: {
      'skip': skip,
      'limit': limit,
    },);
    return response.data;
  }

  Future<Map<String, dynamic>> getArtist(String id) async {
    final response = await _dio.get('${ApiConstants.artists}/$id');
    return response.data;
  }

  Future<List<dynamic>> getArtistTracks(String artistId, {int limit = 50}) async {
    final response = await _dio.get(ApiConstants.tracks, queryParameters: {
      'artist_id': artistId,
      'limit': limit,
    },);
    return response.data;
  }

  Future<List<dynamic>> getArtistAlbums(String artistId, {int limit = 50}) async {
    final response = await _dio.get(ApiConstants.albums, queryParameters: {
      'artist_id': artistId,
      'limit': limit,
    },);
    return response.data;
  }

  // ==================== ALBUMS ====================

  Future<List<dynamic>> getAlbums({int skip = 0, int limit = 20}) async {
    final response = await _dio.get(ApiConstants.albums, queryParameters: {
      'skip': skip,
      'limit': limit,
    },);
    return response.data;
  }

  Future<Map<String, dynamic>> getAlbum(String id) async {
    final response = await _dio.get('${ApiConstants.albums}/$id');
    return response.data;
  }

  Future<List<dynamic>> getAlbumTracks(String albumId, {int limit = 50}) async {
    final response = await _dio.get(ApiConstants.tracks, queryParameters: {
      'album_id': albumId,
      'limit': limit,
    },);
    return response.data;
  }

  // ==================== PLAYLISTS ====================

  Future<List<dynamic>> getPlaylists() async {
    final response = await _dio.get(ApiConstants.playlists);
    return response.data;
  }

  Future<List<dynamic>> getFeaturedPlaylists() async {
    final response = await _dio.get('${ApiConstants.playlists}/featured');
    return response.data;
  }

  Future<Map<String, dynamic>> getPlaylist(String id) async {
    final response = await _dio.get('${ApiConstants.playlists}/$id');
    return response.data;
  }

  Future<Map<String, dynamic>> createPlaylist(String title, {String? description, bool isPublic = true}) async {
    final response = await _dio.post(ApiConstants.playlists, data: {
      'title': title,
      'description': description,
      'is_public': isPublic,
    },);
    return response.data;
  }

  Future<Map<String, dynamic>> uploadPlaylistCover(String playlistId, List<int> imageBytes, String filename) async {
    final formData = FormData.fromMap({
      'file': MultipartFile.fromBytes(
        imageBytes,
        filename: filename,
        contentType: MediaType('image', _imageSubtype(filename)),
      ),
    });
    final response = await _dio.post(ApiConstants.playlistUploadCover(playlistId), data: formData);
    return response.data;
  }

  Future<void> addTrackToPlaylist(String playlistId, String trackId) async {
    await _dio.post('${ApiConstants.playlists}/$playlistId/tracks', data: {
      'track_id': trackId,
    },);
  }

  Future<void> deletePlaylist(String id) async {
    await _dio.delete('${ApiConstants.playlists}/$id');
  }

  Future<void> removeTrackFromPlaylist(String playlistId, String trackId) async {
    await _dio.delete('${ApiConstants.playlists}/$playlistId/tracks/$trackId');
  }

  Future<List<dynamic>> getLikedTracks({int limit = 100}) async {
    final response = await _dio.get('${ApiConstants.tracks}/liked', queryParameters: {
      'limit': limit,
    },);
    return response.data;
  }

  // ==================== SEARCH ====================

  Future<Map<String, dynamic>> search(String query, {String? type, bool ai = false}) async {
    final response = await _dio.get(ApiConstants.search, queryParameters: {
      'q': query,
      if (type != null) 'type': type,
      if (ai) 'ai': true,
    },);
    return response.data;
  }

  // ==================== RECOMMENDATIONS ====================

  Future<Map<String, dynamic>> getRecommendations({int limit = 20}) async {
    final response = await _dio.get(ApiConstants.recommendations, queryParameters: {
      'limit': limit,
    },);
    return response.data;
  }

  Future<Map<String, dynamic>> getWaveRecommendations({int limit = 30}) async {
    final response = await _dio.get(ApiConstants.recommendationsWave, queryParameters: {
      'limit': limit,
    },);
    return response.data;
  }

  Future<Map<String, dynamic>> getSimilarTracks(String trackId, {int limit = 10}) async {
    final response = await _dio.get('${ApiConstants.recommendationsSimilar}/$trackId', queryParameters: {
      'limit': limit,
    },);
    return response.data;
  }

  Future<Map<String, dynamic>> getMoodRecommendations(String mood, {int limit = 20}) async {
    final response = await _dio.get(ApiConstants.recommendationsMood, queryParameters: {
      'mood': mood,
      'limit': limit,
    },);
    return response.data;
  }

  // ==================== LYRICS ====================

  Future<Map<String, dynamic>> getLyrics(String trackId) async {
    final response = await _dio.get(ApiConstants.lyrics(trackId));
    return response.data;
  }

  Future<Map<String, dynamic>> getLyricsAnalysis(String trackId) async {
    final response = await _dio.get(ApiConstants.lyricsAnalysis(trackId));
    return response.data;
  }

  // ==================== RECOGNITION ====================

  /// Recognition runs ffmpeg + spectral matching on the server; cold index load can exceed 15s.
  static const Duration _recognitionSendTimeout = Duration(seconds: 120);
  static const Duration _recognitionReceiveTimeout = Duration(seconds: 120);

  Future<Map<String, dynamic>> identifyAudio(List<int> audioBytes, String filename) async {
    final isWav = filename.toLowerCase().endsWith('.wav');
    final formData = FormData.fromMap({
      'file': MultipartFile.fromBytes(
        audioBytes,
        filename: filename,
        contentType: MediaType('audio', isWav ? 'wav' : 'mpeg'),
      ),
    });
    final response = await _dio.post(
      ApiConstants.identify,
      data: formData,
      options: Options(
        sendTimeout: _recognitionSendTimeout,
        receiveTimeout: _recognitionReceiveTimeout,
      ),
    );
    return response.data;
  }

  // ==================== LISTENING ====================

  Future<void> recordListeningEvent(String trackId, double duration) async {
    await _dio.post(ApiConstants.listeningEvent, data: {
      'track_id': trackId,
      'duration_listened': duration,
    },);
  }

  Future<List<dynamic>> getListeningHistory({int limit = 50}) async {
    final response = await _dio.get(ApiConstants.listeningHistory, queryParameters: {
      'limit': limit,
    },);
    return response.data;
  }

  // ==================== STATS ====================

  Future<Map<String, dynamic>> getUserStats({int days = 30}) async {
    final response = await _dio.get(ApiConstants.userStats, queryParameters: {
      'days': days,
    },);
    return response.data;
  }

  // ==================== AI CHAT ====================

  Future<Map<String, dynamic>> chat(String message) async {
    final response = await _dio.post(ApiConstants.chat, data: {
      'message': message,
    },);
    return response.data;
  }

  String _imageSubtype(String filename) {
    final f = filename.toLowerCase();
    if (f.endsWith('.png')) return 'png';
    if (f.endsWith('.webp')) return 'webp';
    if (f.endsWith('.gif')) return 'gif';
    return 'jpeg';
  }
}
