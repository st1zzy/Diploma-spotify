class ApiConstants {
  /// LAN (текущая Wi‑Fi): пересоберите APK при смене сети или задайте --dart-define.
  /// `flutter run --dart-define=API_BASE_URL=http://ВАШ_LAN_IP:8000/api/v1`
  static const String baseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://172.20.10.2:8000/api/v1',
  );

  /// Эмулятор Android → хост-машина
  static const String baseUrlEmulator = 'http://10.0.2.2:8000/api/v1';
  static const String baseUrlIOS = 'http://localhost:8000/api/v1';

  // Auth
  static const String register = '/auth/register';
  static const String login = '/auth/login';
  static const String refresh = '/auth/refresh';
  static const String me = '/auth/me';
  static const String updateMe = '/auth/me';
  static const String uploadAvatar = '/auth/me/upload-avatar';

  // Tracks
  static const String tracks = '/tracks';
  static const String tracksGenres = '/tracks/genres';
  static const String artists = '/artists';
  static const String albums = '/albums';

  // Playlists
  static const String playlists = '/playlists';
  static String playlistUploadCover(String playlistId) => '/playlists/$playlistId/upload-cover';

  // Search
  static const String search = '/search';

  // Recommendations
  static const String recommendations = '/recommendations';
  static const String recommendationsSimilar = '/recommendations/similar';
  static const String recommendationsMood = '/recommendations/mood';
  static const String recommendationsWave = '/recommendations/wave';

  // AI Chat
  static const String chat = '/chat';

  // Lyrics
  static String lyrics(String trackId) => '/tracks/$trackId/lyrics';
  static String lyricsAnalysis(String trackId) => '/tracks/$trackId/lyrics/analysis';

  // Streaming
  static String stream(String trackId) => '/tracks/$trackId/stream';

  // Recognition
  static const String identify = '/recognition/identify';

  // Spotify
  static const String spotifySearchTracks = '/spotify/search/tracks';
  static const String spotifySearchArtists = '/spotify/search/artists';
  static String spotifyEnrichTrack(String trackId) => '/spotify/enrich/track/$trackId';
  static const String spotifyEnrichAll = '/spotify/enrich/all';

  // Listening
  static const String listeningEvent = '/listening/event';
  static const String listeningHistory = '/listening/history';

  // Stats
  static const String userStats = '/users/me/stats';
}

class StorageKeys {
  static const String accessToken = 'access_token';
  static const String refreshToken = 'refresh_token';
  static const String userId = 'user_id';
}
