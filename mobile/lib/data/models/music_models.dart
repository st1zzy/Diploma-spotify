class TrackModel {
  final String id;
  final String title;
  final String artistId;
  final String? albumId;
  final double duration;
  final String? audioUrl;
  final String? coverUrl;
  final String? genre;
  final double? bpm;
  final int playCount;
  final int likeCount;
  final int popularity;
  final String createdAt;
  final String? artistName;
  final ArtistModel? artist;
  final AlbumModel? album;

  TrackModel({
    required this.id,
    required this.title,
    required this.artistId,
    this.albumId,
    this.duration = 0,
    this.audioUrl,
    this.coverUrl,
    this.genre,
    this.bpm,
    this.playCount = 0,
    this.likeCount = 0,
    this.popularity = 0,
    required this.createdAt,
    this.artistName,
    this.artist,
    this.album,
  });

  factory TrackModel.fromJson(Map<String, dynamic> json) {
    final artistObj =
        json['artist'] != null ? ArtistModel.fromJson(json['artist']) : null;
    return TrackModel(
      id: json['id'],
      title: json['title'],
      artistId: json['artist_id'] ?? '',
      albumId: json['album_id'],
      duration: (json['duration'] ?? 0).toDouble(),
      audioUrl: json['audio_url'],
      coverUrl: json['cover_url'],
      genre: json['genre'],
      bpm: json['bpm']?.toDouble(),
      playCount: json['play_count'] ?? 0,
      likeCount: json['like_count'] ?? 0,
      popularity: json['popularity'] ?? 0,
      createdAt: json['created_at'] ?? '',
      artistName: json['artist_name'] ?? artistObj?.name,
      artist: artistObj,
      album: json['album'] != null ? AlbumModel.fromJson(json['album']) : null,
    );
  }

  String get durationFormatted {
    final minutes = (duration / 60).floor();
    final seconds = (duration % 60).floor();
    return '$minutes:${seconds.toString().padLeft(2, '0')}';
  }

  String get streamUrl => '/tracks/$id/stream';
}

class ArtistModel {
  final String id;
  final String name;
  final String? bio;
  final String? imageUrl;
  final String? genre;
  final int monthlyListeners;

  ArtistModel({
    required this.id,
    required this.name,
    this.bio,
    this.imageUrl,
    this.genre,
    this.monthlyListeners = 0,
  });

  factory ArtistModel.fromJson(Map<String, dynamic> json) {
    return ArtistModel(
      id: json['id'],
      name: json['name'],
      bio: json['bio'],
      imageUrl: json['image_url'],
      genre: json['genre'],
      monthlyListeners: json['monthly_listeners'] ?? 0,
    );
  }
}

class AlbumModel {
  final String id;
  final String title;
  final String artistId;
  final String? artistName;
  final String? coverUrl;
  final String? releaseDate;
  final String? genre;
  final int totalTracks;

  AlbumModel({
    required this.id,
    required this.title,
    required this.artistId,
    this.artistName,
    this.coverUrl,
    this.releaseDate,
    this.genre,
    this.totalTracks = 0,
  });

  int? get releaseYear {
    if (releaseDate == null) return null;
    try {
      return DateTime.parse(releaseDate!).year;
    } catch (_) {
      return null;
    }
  }

  factory AlbumModel.fromJson(Map<String, dynamic> json) {
    return AlbumModel(
      id: json['id'],
      title: json['title'],
      artistId: json['artist_id'] ?? '',
      artistName: json['artist_name'],
      coverUrl: json['cover_url'],
      releaseDate: json['release_date'],
      genre: json['genre'],
      totalTracks: json['total_tracks'] ?? 0,
    );
  }
}

class PlaylistModel {
  final String id;
  final String userId;
  final String title;
  final String? description;
  final String? coverUrl;
  final bool isPublic;
  final String createdAt;
  final List<PlaylistTrackModel> tracks;

  String get name => title;
  int get trackCount => tracks.length;

  PlaylistModel({
    required this.id,
    required this.userId,
    required this.title,
    this.description,
    this.coverUrl,
    this.isPublic = true,
    required this.createdAt,
    this.tracks = const [],
  });

  factory PlaylistModel.fromJson(Map<String, dynamic> json) {
    return PlaylistModel(
      id: json['id'],
      userId: json['user_id'],
      title: json['title'],
      description: json['description'],
      coverUrl: json['cover_url'],
      isPublic: json['is_public'] ?? true,
      createdAt: json['created_at'] ?? '',
      tracks: (json['tracks'] as List<dynamic>?)
              ?.map((t) => PlaylistTrackModel.fromJson(t))
              .toList() ??
          [],
    );
  }
}

class PlaylistTrackModel {
  final String id;
  final String trackId;
  final int position;
  final TrackModel? track;

  PlaylistTrackModel({
    required this.id,
    required this.trackId,
    required this.position,
    this.track,
  });

  factory PlaylistTrackModel.fromJson(Map<String, dynamic> json) {
    return PlaylistTrackModel(
      id: json['id'],
      trackId: json['track_id'],
      position: json['position'],
      track: json['track'] != null ? TrackModel.fromJson(json['track']) : null,
    );
  }
}

class LyricsModel {
  final String id;
  final String trackId;
  final String text;
  final String? syncedLyrics;
  final bool isSynced;
  final String? language;

  /// Milliseconds: real playback is ahead of LRC timestamps when positive (delay highlight / add on seek).
  final int syncOffsetMs;

  LyricsModel({
    required this.id,
    required this.trackId,
    required this.text,
    this.syncedLyrics,
    this.isSynced = false,
    this.language,
    this.syncOffsetMs = 0,
  });

  String get displayText {
    final synced = syncedLyrics?.trim() ?? '';
    final plain = text.trim();
    if (synced.isNotEmpty) {
      return synced;
    }
    return plain;
  }

  factory LyricsModel.fromJson(Map<String, dynamic> json) {
    return LyricsModel(
      id: json['id'],
      trackId: json['track_id'],
      text: json['text'],
      syncedLyrics: json['synced_lyrics'],
      isSynced: json['is_synced'] ?? false,
      language: json['language'],
      syncOffsetMs: (json['sync_offset_ms'] as num?)?.toInt() ?? 0,
    );
  }
}

class LyricsAnalysisModel {
  final String id;
  final String lyricsId;
  final double? sentimentScore;
  final String? sentimentLabel;
  final List<String>? topics;
  final List<String>? keywords;
  final Map<String, dynamic>? emotions;

  LyricsAnalysisModel({
    required this.id,
    required this.lyricsId,
    this.sentimentScore,
    this.sentimentLabel,
    this.topics,
    this.keywords,
    this.emotions,
  });

  factory LyricsAnalysisModel.fromJson(Map<String, dynamic> json) {
    return LyricsAnalysisModel(
      id: json['id'],
      lyricsId: json['lyrics_id'],
      sentimentScore: json['sentiment_score']?.toDouble(),
      sentimentLabel: json['sentiment_label'],
      topics: _normalizeStringList(json['topics']),
      keywords: _normalizeStringList(json['keywords']),
      emotions: json['emotions'] != null
          ? Map<String, dynamic>.from(json['emotions'])
          : null,
    );
  }

  static List<String>? _normalizeStringList(dynamic raw) {
    if (raw is! List) return null;
    final normalized = raw
        .map((item) {
          if (item is String) return item;
          if (item is Map<String, dynamic>) {
            if (item['topic'] is String) return item['topic'] as String;
            if (item['word'] is String) return item['word'] as String;
          }
          if (item is Map) {
            final topic = item['topic'];
            if (topic is String) return topic;
            final word = item['word'];
            if (word is String) return word;
          }
          return item.toString();
        })
        .where((v) => v.trim().isNotEmpty)
        .toList();
    return normalized;
  }
}

class LyricsSearchResult {
  final String? trackId;
  final String? trackTitle;
  final String? artistName;
  final String? snippet;

  LyricsSearchResult({
    this.trackId,
    this.trackTitle,
    this.artistName,
    this.snippet,
  });

  factory LyricsSearchResult.fromJson(Map<String, dynamic> json) {
    return LyricsSearchResult(
      trackId: json['track_id'] ?? json['id'],
      trackTitle: json['track_title'] ?? json['title'],
      artistName: json['artist_name'],
      snippet: json['snippet'] ?? json['text'],
    );
  }

  factory LyricsSearchResult.fromTrack(TrackModel track) {
    return LyricsSearchResult(
      trackId: track.id,
      trackTitle: track.title,
      artistName: track.artistName,
      snippet: null,
    );
  }
}

class SearchResultModel {
  final List<TrackModel> tracks;
  final List<ArtistModel> artists;
  final List<AlbumModel> albums;
  final List<PlaylistModel> playlists;
  final List<LyricsSearchResult> lyricsResults;

  SearchResultModel({
    this.tracks = const [],
    this.artists = const [],
    this.albums = const [],
    this.playlists = const [],
    this.lyricsResults = const [],
  });

  factory SearchResultModel.fromJson(Map<String, dynamic> json) {
    return SearchResultModel(
      tracks: (json['tracks'] as List<dynamic>?)
              ?.map((t) => TrackModel.fromJson(t))
              .toList() ??
          [],
      artists: (json['artists'] as List<dynamic>?)
              ?.map((a) => ArtistModel.fromJson(a))
              .toList() ??
          [],
      albums: (json['albums'] as List<dynamic>?)
              ?.map((a) => AlbumModel.fromJson(a))
              .toList() ??
          [],
      playlists: (json['playlists'] as List<dynamic>?)
              ?.map((p) => PlaylistModel.fromJson(p))
              .toList() ??
          [],
      lyricsResults: (json['lyrics_matches'] as List<dynamic>?)
              ?.map(
                (t) => t is Map<String, dynamic>
                    ? (t.containsKey('track_id')
                        ? LyricsSearchResult.fromJson(t)
                        : LyricsSearchResult.fromTrack(TrackModel.fromJson(t)))
                    : LyricsSearchResult(trackTitle: t.toString()),
              )
              .toList() ??
          [],
    );
  }

  bool get isEmpty =>
      tracks.isEmpty &&
      artists.isEmpty &&
      albums.isEmpty &&
      playlists.isEmpty &&
      lyricsResults.isEmpty;
}

class RecommendationModel {
  final List<TrackModel> tracks;
  final String strategy;

  RecommendationModel({
    this.tracks = const [],
    this.strategy = 'popular',
  });

  factory RecommendationModel.fromJson(Map<String, dynamic> json) {
    return RecommendationModel(
      tracks: (json['tracks'] as List<dynamic>?)
              ?.map((t) => TrackModel.fromJson(t))
              .toList() ??
          [],
      strategy: json['strategy'] ?? 'popular',
    );
  }
}

class RecognitionCandidate {
  final String trackId;
  final String? title;
  final String? artist;
  final double score;

  RecognitionCandidate({
    required this.trackId,
    this.title,
    this.artist,
    this.score = 0,
  });

  factory RecognitionCandidate.fromJson(Map<String, dynamic> json) {
    return RecognitionCandidate(
      trackId: json['track_id'] ?? '',
      title: json['title'],
      artist: json['artist'],
      score: (json['score'] ?? 0).toDouble(),
    );
  }
}

class RecognitionResultModel {
  final TrackModel? track;
  final double confidence;
  final bool matched;
  final List<RecognitionCandidate> debugTop5;

  String? get trackId => track?.id;
  String? get trackTitle => track?.title;
  String? get artistName => track?.artistName;

  RecognitionResultModel({
    this.track,
    this.confidence = 0,
    this.matched = false,
    this.debugTop5 = const [],
  });

  factory RecognitionResultModel.fromJson(Map<String, dynamic> json) {
    return RecognitionResultModel(
      track: json['track'] != null ? TrackModel.fromJson(json['track']) : null,
      confidence: (json['confidence'] ?? 0).toDouble(),
      matched: json['matched'] ?? false,
      debugTop5: (json['debug_top5'] as List<dynamic>?)
              ?.map((e) => RecognitionCandidate.fromJson(e as Map<String, dynamic>))
              .toList() ??
          [],
    );
  }
}

// ==================== LISTENING HISTORY ====================

class ListeningHistoryModel {
  final String id;
  final String trackId;
  final String listenedAt;
  final double durationListened;
  final TrackModel? track;

  ListeningHistoryModel({
    required this.id,
    required this.trackId,
    required this.listenedAt,
    this.durationListened = 0,
    this.track,
  });

  factory ListeningHistoryModel.fromJson(Map<String, dynamic> json) {
    return ListeningHistoryModel(
      id: json['id'],
      trackId: json['track_id'],
      listenedAt: json['listened_at'] ?? '',
      durationListened: (json['duration_listened'] ?? 0).toDouble(),
      track: json['track'] != null ? TrackModel.fromJson(json['track']) : null,
    );
  }
}

// ==================== USER STATS ====================

class UserStatsModel {
  final double totalListeningSeconds;
  final double totalListeningMinutes;
  final double totalListeningHours;
  final int totalListens;
  final int uniqueTracks;
  final int totalLikes;
  final int totalPlaylists;
  final List<GenreStatModel> topGenres;
  final List<ArtistStatModel> topArtists;
  final List<ActivityDayModel> activity;

  UserStatsModel({
    this.totalListeningSeconds = 0,
    this.totalListeningMinutes = 0,
    this.totalListeningHours = 0,
    this.totalListens = 0,
    this.uniqueTracks = 0,
    this.totalLikes = 0,
    this.totalPlaylists = 0,
    this.topGenres = const [],
    this.topArtists = const [],
    this.activity = const [],
  });

  factory UserStatsModel.fromJson(Map<String, dynamic> json) {
    return UserStatsModel(
      totalListeningSeconds: (json['total_listening_seconds'] ?? 0).toDouble(),
      totalListeningMinutes: (json['total_listening_minutes'] ?? 0).toDouble(),
      totalListeningHours: (json['total_listening_hours'] ?? 0).toDouble(),
      totalListens: json['total_listens'] ?? 0,
      uniqueTracks: json['unique_tracks'] ?? 0,
      totalLikes: json['total_likes'] ?? 0,
      totalPlaylists: json['total_playlists'] ?? 0,
      topGenres: (json['top_genres'] as List<dynamic>?)
              ?.map((g) => GenreStatModel.fromJson(g))
              .toList() ??
          [],
      topArtists: (json['top_artists'] as List<dynamic>?)
              ?.map((a) => ArtistStatModel.fromJson(a))
              .toList() ??
          [],
      activity: (json['activity'] as List<dynamic>?)
              ?.map((d) => ActivityDayModel.fromJson(d))
              .toList() ??
          [],
    );
  }
}

class GenreStatModel {
  final String genre;
  final int count;

  GenreStatModel({required this.genre, required this.count});

  factory GenreStatModel.fromJson(Map<String, dynamic> json) {
    return GenreStatModel(
      genre: json['genre'] ?? 'Unknown',
      count: json['count'] ?? 0,
    );
  }
}

class ArtistStatModel {
  final String id;
  final String name;
  final String? imageUrl;
  final int count;

  ArtistStatModel({
    required this.id,
    required this.name,
    this.imageUrl,
    required this.count,
  });

  factory ArtistStatModel.fromJson(Map<String, dynamic> json) {
    return ArtistStatModel(
      id: json['id'] ?? '',
      name: json['name'] ?? 'Unknown',
      imageUrl: json['image_url'],
      count: json['count'] ?? 0,
    );
  }
}

class ActivityDayModel {
  final String? date;
  final int count;
  final double duration;

  ActivityDayModel({this.date, required this.count, this.duration = 0});

  factory ActivityDayModel.fromJson(Map<String, dynamic> json) {
    return ActivityDayModel(
      date: json['date'],
      count: json['count'] ?? 0,
      duration: (json['duration'] ?? 0).toDouble(),
    );
  }
}
