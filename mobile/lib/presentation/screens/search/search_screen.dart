import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import '../../../core/di/injection.dart';
import '../../../core/i18n/app_strings.dart';
import '../../../data/repositories/music_repository.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/url_utils.dart';
import '../../../data/models/music_models.dart';
import '../../blocs/player/player_bloc.dart';
import '../../blocs/search/search_cubit.dart';
import '../../widgets/track_tile.dart';

class SearchScreen extends StatelessWidget {
  const SearchScreen({super.key});

  static const Map<String, String> _genreImageByName = {
    'Pop': 'https://i.scdn.co/image/ab67616d0000b2737b9888dc365b8f957c63df14',
    'Hip-Hop':
        'https://i.scdn.co/image/ab67616d0000b273eab40fc794b88b9d1e012578',
    'Rock': 'https://i.scdn.co/image/ab67616d0000b2736d67f986db26f2ea8d04af50',
    'R&B': 'https://i.scdn.co/image/ab67616d0000b2736dee21d6cd1823e4d6231d37',
    'Electronic':
        'https://i.scdn.co/image/ab67616d0000b273f6e5ecf2ea07f1022a7c688e',
    'Indie': 'https://i.scdn.co/image/ab67616d0000b2731715e969cebc46c3523a85b1',
    'Kazakh':
        'https://i.scdn.co/image/ab67616d0000b27387c67adaa029fc8c5f899986',
    'Jazz': 'https://i.scdn.co/image/ab67616d0000b2732b4eef5aca260014109ce1bf',
    'Classical':
        'https://i.scdn.co/image/ab67616d0000b273051df2b036a251940d63c050',
    'other':
        'https://i.scdn.co/image/ab67616d0000b273ba5db46f4b838ef6027e6f96',
  };

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(context.t.search)),
      body: BlocBuilder<SearchCubit, SearchState>(
        builder: (context, state) {
          return ListView(
            padding: const EdgeInsets.only(top: 8, bottom: 96),
            children: [
              Padding(
                padding:
                    const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                child: TextField(
                  readOnly: true,
                  onTap: () {
                    Navigator.of(context).push(
                      MaterialPageRoute(
                        builder: (_) => BlocProvider.value(
                          value: context.read<SearchCubit>(),
                          child: const SearchInputScreen(),
                        ),
                      ),
                    );
                  },
                  decoration: InputDecoration(
                    hintText: context.t.searchHint,
                    prefixIcon: const Icon(
                      Icons.search_rounded,
                      color: AppColors.textSecondary,
                    ),
                    filled: true,
                    fillColor: AppColors.surface,
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                      borderSide: BorderSide.none,
                    ),
                  ),
                ),
              ),
              if (state.recentItems.isNotEmpty) ...[
                _StaticHeader(title: context.t.recentSearches),
                ...state.recentItems.map(
                  (item) => _HistoryTile(item: item),
                ),
                const SizedBox(height: 8),
              ],
              const _SearchGenresApiSection(imageByName: _genreImageByName),
              const SizedBox(height: 8),
              const _FeaturedPlaylistsSection(),
            ],
          );
        },
      ),
    );
  }
}

int _searchGenreSortKey(String g) {
  const order = [
    'Pop',
    'Hip-Hop',
    'Rock',
    'R&B',
    'Electronic',
    'Indie',
    'Kazakh',
    'Jazz',
    'Classical',
  ];
  final i = order.indexOf(g);
  return i >= 0 ? i : 100;
}

class _SearchGenresApiSection extends StatefulWidget {
  final Map<String, String> imageByName;

  const _SearchGenresApiSection({required this.imageByName});

  @override
  State<_SearchGenresApiSection> createState() =>
      _SearchGenresApiSectionState();
}

class _SearchGenresApiSectionState extends State<_SearchGenresApiSection> {
  List<String>? _genres;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final g = await getIt<MusicRepository>().getTrackGenres();
      if (!mounted) return;
      g.sort((a, b) => _searchGenreSortKey(a).compareTo(_searchGenreSortKey(b)));
      setState(() {
        _genres = g;
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _genres = [];
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Padding(
        padding: EdgeInsets.symmetric(vertical: 32),
        child: Center(
          child: SizedBox(
            width: 28,
            height: 28,
            child: CircularProgressIndicator(
              strokeWidth: 2,
              color: AppColors.primary,
            ),
          ),
        ),
      );
    }
    final genres = _genres ?? [];
    if (genres.isEmpty) return const SizedBox.shrink();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _StaticHeader(title: context.t.browseGenres),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: GridView.builder(
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            itemCount: genres.length,
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: 2,
              mainAxisSpacing: 8,
              crossAxisSpacing: 8,
              childAspectRatio: 2.35,
            ),
            itemBuilder: (context, index) {
              final genre = genres[index];
              return _GenreTile(
                genre: genre,
                imageUrl: widget.imageByName[genre],
                onTap: () =>
                    context.push('/genre/${Uri.encodeComponent(genre)}'),
              );
            },
          ),
        ),
      ],
    );
  }
}

class _FeaturedPlaylistsSection extends StatefulWidget {
  const _FeaturedPlaylistsSection();

  @override
  State<_FeaturedPlaylistsSection> createState() =>
      _FeaturedPlaylistsSectionState();
}

class _FeaturedPlaylistsSectionState extends State<_FeaturedPlaylistsSection> {
  List<PlaylistModel>? _playlists;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final p = await getIt<MusicRepository>().getFeaturedPlaylists();
      if (!mounted) return;
      setState(() {
        _playlists = p;
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _playlists = [];
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) return const SizedBox.shrink();
    final playlists = _playlists ?? [];
    if (playlists.isEmpty) return const SizedBox.shrink();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _StaticHeader(title: context.t.playlists),
        SizedBox(
          height: 180,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 16),
            itemCount: playlists.length,
            separatorBuilder: (_, __) => const SizedBox(width: 12),
            itemBuilder: (ctx, i) {
              final pl = playlists[i];
              final cover = resolveApiUrl(pl.coverUrl);
              return GestureDetector(
                onTap: () => ctx.push('/playlist/${pl.id}'),
                child: SizedBox(
                  width: 140,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Container(
                        width: 140,
                        height: 140,
                        decoration: BoxDecoration(
                          borderRadius: BorderRadius.circular(10),
                          color: AppColors.surface,
                          image: cover != null
                              ? DecorationImage(
                                  image: NetworkImage(cover),
                                  fit: BoxFit.cover,
                                )
                              : null,
                        ),
                        child: cover == null
                            ? const Icon(Icons.playlist_play_rounded,
                                color: AppColors.textSecondary, size: 40)
                            : null,
                      ),
                      const SizedBox(height: 6),
                      Text(
                        pl.name,
                        style: const TextStyle(
                          color: AppColors.textPrimary,
                          fontWeight: FontWeight.w600,
                          fontSize: 13,
                        ),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ],
                  ),
                ),
              );
            },
          ),
        ),
      ],
    );
  }
}

class SearchInputScreen extends StatefulWidget {
  const SearchInputScreen({super.key});

  @override
  State<SearchInputScreen> createState() => _SearchInputScreenState();
}

class _SearchInputScreenState extends State<SearchInputScreen>
    with SingleTickerProviderStateMixin {
  final _searchController = TextEditingController();
  late TabController _tabController;
  Timer? _debounce;

  static const _tabTypes = [null, 'track', 'artist', 'album'];

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 4, vsync: this);
    _tabController.addListener(_onTabChanged);
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _searchController.dispose();
    _tabController.removeListener(_onTabChanged);
    _tabController.dispose();
    super.dispose();
  }

  void _onTabChanged() {
    if (_tabController.indexIsChanging) return;
    if (!mounted) return;
    final query = _searchController.text.trim();
    if (query.isNotEmpty) _performSearch(query);
  }

  String? get _currentType => _tabTypes[_tabController.index];

  void _performSearch(String query) {
    if (query.isEmpty) return;
    context.read<SearchCubit>().search(query, type: _currentType);
  }

  void _onSearch(String query) {
    _debounce?.cancel();
    if (query.trim().isEmpty) {
      context.read<SearchCubit>().clear();
      return;
    }
    _debounce = Timer(const Duration(milliseconds: 320), () {
      if (!mounted) return;
      _performSearch(query.trim());
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          icon: const Icon(Icons.arrow_back_rounded),
          onPressed: () => Navigator.of(context).pop(),
        ),
        title: TextField(
          controller: _searchController,
          autofocus: true,
          style: const TextStyle(color: AppColors.textPrimary),
          decoration: InputDecoration(
            hintText: context.t.searchHint,
            border: InputBorder.none,
            suffixIcon: _searchController.text.isNotEmpty
                ? IconButton(
                    icon: const Icon(Icons.close_rounded),
                    onPressed: () {
                      _searchController.clear();
                      context.read<SearchCubit>().clear();
                      setState(() {});
                    },
                  )
                : null,
          ),
          onChanged: (value) {
            setState(() {});
            _onSearch(value);
          },
          onSubmitted: (value) {
            _debounce?.cancel();
            if (value.trim().isNotEmpty) _performSearch(value.trim());
          },
        ),
        bottom: TabBar(
          controller: _tabController,
          isScrollable: true,
          tabAlignment: TabAlignment.start,
          tabs: [
            Tab(text: context.t.tabAll),
            Tab(text: context.t.tabTracks),
            Tab(text: context.t.tabArtists),
            Tab(text: context.t.tabAlbums),
          ],
          labelColor: AppColors.primary,
          unselectedLabelColor: AppColors.textSecondary,
          indicatorColor: AppColors.primary,
        ),
      ),
      body: BlocBuilder<SearchCubit, SearchState>(
        builder: (context, state) {
          if (state.query.isEmpty && state.results == null) {
            if (state.recentItems.isEmpty) {
              return _EmptyResult(text: context.t.findMusic);
            }
            return ListView(
              children: [
                _StaticHeader(title: context.t.recentSearches),
                ...state.recentItems.map((item) => _HistoryTile(item: item)),
              ],
            );
          }
          if (state.isLoading) {
            return const Center(
              child: CircularProgressIndicator(color: AppColors.primary),
            );
          }
          if (state.error != null) {
            return Center(
              child: Text(
                state.error!,
                style: const TextStyle(color: AppColors.error),
              ),
            );
          }
          final result = state.results;
          if (result == null) return const SizedBox.shrink();

          return TabBarView(
            controller: _tabController,
            children: [
              _buildAllResults(result),
              _buildTrackResults(result.tracks),
              _buildArtistResults(result.artists),
              _buildAlbumResults(result.albums),
            ],
          );
        },
      ),
    );
  }

  Widget _buildAllResults(SearchResultModel result) {
    if (result.isEmpty) return _EmptyResult(text: context.t.nothingFound);
    return ListView(
      children: [
        if (result.tracks.isNotEmpty) ...[
          _SectionHeader(
            title: context.t.tabTracks,
            count: result.tracks.length,
            onTap: () => _tabController.animateTo(1),
          ),
          ...result.tracks.take(5).map((track) => _buildTrackTile(track)),
        ],
        if (result.artists.isNotEmpty) ...[
          _SectionHeader(
            title: context.t.tabArtists,
            count: result.artists.length,
            onTap: () => _tabController.animateTo(2),
          ),
          ...result.artists.take(3).map(
                (artist) => _ArtistTile(
                  artist: artist,
                  onTap: () async {
                    await context.read<SearchCubit>().rememberArtist(artist);
                    if (!mounted) return;
                    context.push('/artist/${artist.id}');
                  },
                ),
              ),
        ],
        if (result.albums.isNotEmpty) ...[
          _SectionHeader(
            title: context.t.tabAlbums,
            count: result.albums.length,
            onTap: () => _tabController.animateTo(3),
          ),
          ...result.albums.take(3).map(
                (album) => _AlbumTile(
                  album: album,
                  onTap: () async {
                    await context.read<SearchCubit>().rememberAlbum(album);
                    if (!mounted) return;
                    context.push('/album/${album.id}');
                  },
                ),
              ),
        ],
        if (result.playlists.isNotEmpty) ...[
          _SectionHeader(
            title: context.t.playlists,
            count: result.playlists.length,
            onTap: () {},
          ),
          ...result.playlists.take(3).map(
                (playlist) => _PlaylistTile(
                  playlist: playlist,
                  onTap: () async {
                    await context
                        .read<SearchCubit>()
                        .rememberPlaylist(playlist);
                    if (!mounted) return;
                    context.push('/playlist/${playlist.id}');
                  },
                ),
              ),
        ],
        const SizedBox(height: 80),
      ],
    );
  }

  Widget _buildTrackResults(List<TrackModel> tracks) {
    if (tracks.isEmpty) return _EmptyResult(text: context.t.tracksNotFound);
    return ListView.builder(
      itemCount: tracks.length,
      itemBuilder: (_, index) => _buildTrackTile(tracks[index]),
    );
  }

  Widget _buildArtistResults(List<ArtistModel> artists) {
    if (artists.isEmpty) return _EmptyResult(text: context.t.artistsNotFound);
    return ListView.builder(
      itemCount: artists.length,
      itemBuilder: (_, index) {
        final artist = artists[index];
        return _ArtistTile(
          artist: artist,
          onTap: () async {
            await context.read<SearchCubit>().rememberArtist(artist);
            if (!mounted) return;
            context.push('/artist/${artist.id}');
          },
        );
      },
    );
  }

  Widget _buildAlbumResults(List<AlbumModel> albums) {
    if (albums.isEmpty) return _EmptyResult(text: context.t.albumsNotFound);
    return ListView.builder(
      itemCount: albums.length,
      itemBuilder: (_, index) {
        final album = albums[index];
        return _AlbumTile(
          album: album,
          onTap: () async {
            await context.read<SearchCubit>().rememberAlbum(album);
            if (!mounted) return;
            context.push('/album/${album.id}');
          },
        );
      },
    );
  }

  Widget _buildTrackTile(TrackModel track) {
    return TrackTile(
      track: track,
      queue: stateQueue(track),
      onTap: () async {
        await context.read<SearchCubit>().rememberTrack(track);
        if (!mounted) return;
        context.read<PlayerBloc>().add(
              PlayerPlayRequested(
                track: track,
                queue: stateQueue(track),
              ),
            );
      },
    );
  }

  List<TrackModel> stateQueue(TrackModel selectedTrack) {
    final tracks =
        context.read<SearchCubit>().state.results?.tracks ?? const [];
    if (tracks.isEmpty) return [selectedTrack];
    return tracks;
  }
}

class _SectionHeader extends StatelessWidget {
  final String title;
  final int count;
  final VoidCallback onTap;
  const _SectionHeader({
    required this.title,
    required this.count,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 16, 8, 4),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(
            title,
            style: const TextStyle(
              color: AppColors.textPrimary,
              fontWeight: FontWeight.bold,
              fontSize: 16,
            ),
          ),
          TextButton(
            onPressed: onTap,
            child: Text(
              context.t.allCount(count),
              style: const TextStyle(fontSize: 13),
            ),
          ),
        ],
      ),
    );
  }
}

class _EmptyResult extends StatelessWidget {
  final String text;
  const _EmptyResult({required this.text});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Text(
        text,
        style: const TextStyle(color: AppColors.textSecondary, fontSize: 15),
      ),
    );
  }
}

class _StaticHeader extends StatelessWidget {
  final String title;
  const _StaticHeader({required this.title});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 8),
      child: Text(
        title,
        style: const TextStyle(
          color: AppColors.textPrimary,
          fontWeight: FontWeight.bold,
          fontSize: 16,
        ),
      ),
    );
  }
}

class _GenreTile extends StatelessWidget {
  final String genre;
  final String? imageUrl;
  final VoidCallback onTap;

  const _GenreTile({
    required this.genre,
    required this.imageUrl,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.transparent,
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Ink(
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(12),
            color: AppColors.surface,
            image: imageUrl != null
                ? DecorationImage(
                    image: NetworkImage(imageUrl!),
                    fit: BoxFit.cover,
                    colorFilter: ColorFilter.mode(
                      Colors.black.withValues(alpha: 0.45),
                      BlendMode.darken,
                    ),
                  )
                : null,
          ),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            child: Align(
              alignment: Alignment.centerLeft,
              child: Text(
                genre,
                style: const TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _HistoryTile extends StatelessWidget {
  final SearchHistoryItem item;
  const _HistoryTile({required this.item});

  @override
  Widget build(BuildContext context) {
    final resolvedImage = resolveApiUrl(item.imageUrl);
    return ListTile(
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 2),
      leading: _HistoryLeading(type: item.type, imageUrl: resolvedImage),
      title: Text(
        item.title,
        style: const TextStyle(color: AppColors.textPrimary),
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
      ),
      subtitle: item.subtitle == null || item.subtitle!.isEmpty
          ? null
          : Text(
              item.subtitle!,
              style: const TextStyle(color: AppColors.textSecondary),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
      onTap: () {
        switch (item.type) {
          case SearchHistoryType.track:
            context.push('/track/${item.id}');
            return;
          case SearchHistoryType.artist:
            context.push('/artist/${item.id}');
            return;
          case SearchHistoryType.album:
            context.push('/album/${item.id}');
            return;
          case SearchHistoryType.playlist:
            context.push('/playlist/${item.id}');
            return;
        }
      },
    );
  }
}

class _HistoryLeading extends StatelessWidget {
  final SearchHistoryType type;
  final String? imageUrl;

  const _HistoryLeading({
    required this.type,
    required this.imageUrl,
  });

  @override
  Widget build(BuildContext context) {
    final icon = switch (type) {
      SearchHistoryType.track => Icons.music_note_rounded,
      SearchHistoryType.artist => Icons.person_rounded,
      SearchHistoryType.album => Icons.album_rounded,
      SearchHistoryType.playlist => Icons.playlist_play_rounded,
    };
    if (type == SearchHistoryType.artist) {
      return CircleAvatar(
        backgroundColor: AppColors.surface,
        backgroundImage: imageUrl != null ? NetworkImage(imageUrl!) : null,
        child: imageUrl == null
            ? Icon(icon, color: AppColors.textSecondary)
            : null,
      );
    }
    return Container(
      width: 46,
      height: 46,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(8),
        color: AppColors.surface,
        image: imageUrl != null
            ? DecorationImage(image: NetworkImage(imageUrl!), fit: BoxFit.cover)
            : null,
      ),
      child:
          imageUrl == null ? Icon(icon, color: AppColors.textSecondary) : null,
    );
  }
}

class _ArtistTile extends StatelessWidget {
  final ArtistModel artist;
  final VoidCallback onTap;

  const _ArtistTile({
    required this.artist,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final image = resolveApiUrl(artist.imageUrl);
    return ListTile(
      leading: CircleAvatar(
        backgroundColor: AppColors.surface,
        backgroundImage: image != null ? NetworkImage(image) : null,
        child: image == null
            ? const Icon(Icons.person_rounded, color: AppColors.textSecondary)
            : null,
      ),
      title: Text(
        artist.name,
        style: const TextStyle(color: AppColors.textPrimary),
      ),
      subtitle: artist.genre == null
          ? null
          : Text(
              artist.genre!,
              style: const TextStyle(
                color: AppColors.textSecondary,
                fontSize: 12,
              ),
            ),
      onTap: onTap,
    );
  }
}

class _AlbumTile extends StatelessWidget {
  final AlbumModel album;
  final VoidCallback onTap;

  const _AlbumTile({
    required this.album,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final cover = resolveApiUrl(album.coverUrl);
    return ListTile(
      leading: Container(
        width: 50,
        height: 50,
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(6),
          color: AppColors.surface,
          image: cover != null
              ? DecorationImage(image: NetworkImage(cover), fit: BoxFit.cover)
              : null,
        ),
        child: cover == null
            ? const Icon(Icons.album_rounded, color: AppColors.textSecondary)
            : null,
      ),
      title: Text(
        album.title,
        style: const TextStyle(color: AppColors.textPrimary),
      ),
      subtitle: Text(
        album.artistName ?? '',
        style: const TextStyle(color: AppColors.textSecondary),
      ),
      onTap: onTap,
    );
  }
}

class _PlaylistTile extends StatelessWidget {
  final PlaylistModel playlist;
  final VoidCallback onTap;

  const _PlaylistTile({
    required this.playlist,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final cover = resolveApiUrl(playlist.coverUrl);
    return ListTile(
      leading: Container(
        width: 50,
        height: 50,
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(6),
          color: AppColors.surface,
          image: cover != null
              ? DecorationImage(image: NetworkImage(cover), fit: BoxFit.cover)
              : null,
        ),
        child: cover == null
            ? const Icon(
                Icons.playlist_play_rounded,
                color: AppColors.textSecondary,
              )
            : null,
      ),
      title: Text(
        playlist.name,
        style: const TextStyle(color: AppColors.textPrimary),
      ),
      subtitle: Text(
        context.t.trackCount(playlist.trackCount),
        style: const TextStyle(color: AppColors.textSecondary),
      ),
      onTap: onTap,
    );
  }
}
