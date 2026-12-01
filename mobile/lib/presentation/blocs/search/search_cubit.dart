import 'dart:convert';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:equatable/equatable.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../../../data/models/music_models.dart';
import '../../../data/repositories/music_repository.dart';

enum SearchHistoryType { track, artist, album, playlist }

class SearchHistoryItem extends Equatable {
  final SearchHistoryType type;
  final String id;
  final String title;
  final String? subtitle;
  final String? imageUrl;

  const SearchHistoryItem({
    required this.type,
    required this.id,
    required this.title,
    this.subtitle,
    this.imageUrl,
  });

  String get uniqueKey => '${type.name}:$id';

  Map<String, dynamic> toJson() => {
        'type': type.name,
        'id': id,
        'title': title,
        'subtitle': subtitle,
        'image_url': imageUrl,
      };

  factory SearchHistoryItem.fromJson(Map<String, dynamic> json) {
    final typeName = (json['type'] as String?) ?? SearchHistoryType.track.name;
    final type = SearchHistoryType.values.firstWhere(
      (v) => v.name == typeName,
      orElse: () => SearchHistoryType.track,
    );
    return SearchHistoryItem(
      type: type,
      id: (json['id'] as String?) ?? '',
      title: (json['title'] as String?) ?? '',
      subtitle: json['subtitle'] as String?,
      imageUrl: json['image_url'] as String?,
    );
  }

  @override
  List<Object?> get props => [type, id, title, subtitle, imageUrl];
}

// State
class SearchState extends Equatable {
  final SearchResultModel? results;
  final bool isLoading;
  final bool aiMode;
  final String query;
  final String? error;
  final List<SearchHistoryItem> recentItems;

  const SearchState({
    this.results,
    this.isLoading = false,
    this.aiMode = false,
    this.query = '',
    this.error,
    this.recentItems = const [],
  });

  SearchState copyWith({
    SearchResultModel? results,
    bool? isLoading,
    bool? aiMode,
    String? query,
    String? error,
    List<SearchHistoryItem>? recentItems,
  }) {
    return SearchState(
      results: results ?? this.results,
      isLoading: isLoading ?? this.isLoading,
      aiMode: aiMode ?? this.aiMode,
      query: query ?? this.query,
      error: error,
      recentItems: recentItems ?? this.recentItems,
    );
  }

  @override
  List<Object?> get props =>
      [results, isLoading, aiMode, query, error, recentItems];
}

// Cubit
class SearchCubit extends Cubit<SearchState> {
  static const _recentItemsKey = 'search_recent_items_v2';
  static const _recentItemsLimit = 10;
  final MusicRepository _repository;

  SearchCubit(this._repository) : super(const SearchState()) {
    _loadRecentItems();
  }

  Future<void> search(String query, {String? type}) async {
    if (query.trim().isEmpty) {
      clear();
      return;
    }

    emit(state.copyWith(isLoading: true, query: query, error: null));

    try {
      final results =
          await _repository.search(query, type: type, ai: state.aiMode);
      emit(state.copyWith(results: results, isLoading: false));
    } catch (e) {
      emit(
        state.copyWith(
          isLoading: false,
          error: 'Search failed. Try again.',
        ),
      );
    }
  }

  void clear() {
    emit(SearchState(aiMode: state.aiMode, recentItems: state.recentItems));
  }

  void setAiMode(bool enabled) {
    emit(state.copyWith(aiMode: enabled, error: null));
  }

  Future<void> rememberTrack(TrackModel track) async {
    await rememberItem(
      SearchHistoryItem(
        type: SearchHistoryType.track,
        id: track.id,
        title: track.title,
        subtitle: track.artistName,
        imageUrl: track.coverUrl,
      ),
    );
  }

  Future<void> rememberArtist(ArtistModel artist) async {
    await rememberItem(
      SearchHistoryItem(
        type: SearchHistoryType.artist,
        id: artist.id,
        title: artist.name,
        subtitle: artist.genre,
        imageUrl: artist.imageUrl,
      ),
    );
  }

  Future<void> rememberAlbum(AlbumModel album) async {
    await rememberItem(
      SearchHistoryItem(
        type: SearchHistoryType.album,
        id: album.id,
        title: album.title,
        subtitle: album.artistName,
        imageUrl: album.coverUrl,
      ),
    );
  }

  Future<void> rememberPlaylist(PlaylistModel playlist) async {
    await rememberItem(
      SearchHistoryItem(
        type: SearchHistoryType.playlist,
        id: playlist.id,
        title: playlist.name,
        subtitle: '${playlist.trackCount} tracks',
        imageUrl: playlist.coverUrl,
      ),
    );
  }

  Future<void> rememberItem(SearchHistoryItem item) async {
    if (item.id.isEmpty || item.title.trim().isEmpty) {
      return;
    }
    final updated = <SearchHistoryItem>[
      item,
      ...state.recentItems.where((v) => v.uniqueKey != item.uniqueKey),
    ];
    if (updated.length > _recentItemsLimit) {
      updated.removeRange(_recentItemsLimit, updated.length);
    }
    emit(state.copyWith(recentItems: updated));
    await _saveRecentItems(updated);
  }

  Future<void> _loadRecentItems() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getStringList(_recentItemsKey) ?? const [];
      final items = raw
          .map(_decodeHistoryItem)
          .whereType<SearchHistoryItem>()
          .toList(growable: false);
      if (!isClosed) {
        emit(state.copyWith(recentItems: items));
      }
    } catch (_) {
      // Ignore cache errors, search remains functional.
    }
  }

  Future<void> _saveRecentItems(List<SearchHistoryItem> items) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setStringList(
        _recentItemsKey,
        items.map(_encodeHistoryItem).toList(growable: false),
      );
    } catch (_) {
      // Ignore cache errors.
    }
  }

  static String _encodeHistoryItem(SearchHistoryItem item) {
    return jsonEncode(item.toJson());
  }

  static SearchHistoryItem? _decodeHistoryItem(String raw) {
    try {
      final data = jsonDecode(raw);
      if (data is! Map<String, dynamic>) return null;
      final item = SearchHistoryItem.fromJson(data);
      if (item.id.isEmpty || item.title.trim().isEmpty) return null;
      return item;
    } catch (_) {
      return null;
    }
  }
}
