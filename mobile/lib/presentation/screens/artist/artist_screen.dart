import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import '../../../core/i18n/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../data/models/music_models.dart';
import '../../../data/repositories/music_repository.dart';
import '../../../core/di/injection.dart';
import '../../blocs/player/player_bloc.dart';
import '../../widgets/mini_player.dart';
import '../../widgets/track_tile.dart';

class ArtistScreen extends StatefulWidget {
  final String artistId;
  const ArtistScreen({super.key, required this.artistId});

  @override
  State<ArtistScreen> createState() => _ArtistScreenState();
}

class _ArtistScreenState extends State<ArtistScreen> {
  ArtistModel? _artist;
  List<TrackModel> _tracks = [];
  List<AlbumModel> _albums = [];
  bool _loading = true;
  bool _showAllTracks = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final repo = getIt<MusicRepository>();
      final artist = await repo.getArtist(widget.artistId);
      final tracks = await repo.getArtistTracks(widget.artistId);
      final albums = await repo.getArtistAlbums(widget.artistId);
      setState(() {
        _artist = artist;
        _tracks = tracks;
        // Sort by popularity descending for top tracks
        _tracks.sort((a, b) => b.popularity.compareTo(a.popularity));
        _albums = albums;
        _loading = false;
      });
    } catch (e) {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return Scaffold(
        appBar: AppBar(),
        body: const Center(
          child: CircularProgressIndicator(color: AppColors.primary),
        ),
      );
    }
    if (_artist == null) {
      return Scaffold(
        appBar: AppBar(),
        body: Center(
          child: Text(
            context.t.artistNotFound,
            style: const TextStyle(color: AppColors.textSecondary),
          ),
        ),
      );
    }

    return Scaffold(
      bottomNavigationBar: const ScaffoldBottomPlayerBar(),
      body: CustomScrollView(
        slivers: [
          SliverAppBar(
            expandedHeight: 250,
            pinned: true,
            flexibleSpace: FlexibleSpaceBar(
              title: Text(
                _artist!.name,
                style: const TextStyle(fontWeight: FontWeight.bold),
              ),
              background: Container(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: [
                      AppColors.primary.withValues(alpha: 0.4),
                      AppColors.background,
                    ],
                  ),
                ),
                child: Center(
                  child: CircleAvatar(
                    radius: 60,
                    backgroundColor: AppColors.surface,
                    backgroundImage: _artist!.imageUrl != null
                        ? NetworkImage(_artist!.imageUrl!)
                        : null,
                    child: _artist!.imageUrl == null
                        ? const Icon(
                            Icons.person_rounded,
                            color: AppColors.textSecondary,
                            size: 48,
                          )
                        : null,
                  ),
                ),
              ),
            ),
          ),
          if (_artist!.bio != null)
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Text(
                  _artist!.bio!,
                  style: const TextStyle(
                    color: AppColors.textSecondary,
                    fontSize: 14,
                    height: 1.5,
                  ),
                ),
              ),
            ),
          if (_tracks.isNotEmpty) ...[
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(
                      _showAllTracks
                          ? context.t.tabTracks
                          : context.t.popularTracks,
                      style: const TextStyle(
                        color: AppColors.textPrimary,
                        fontWeight: FontWeight.bold,
                        fontSize: 18,
                      ),
                    ),
                    Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        TextButton(
                          onPressed: () {
                            context.read<PlayerBloc>().add(
                                  PlayerPlayRequested(
                                    track: _tracks.first,
                                    queue: _tracks,
                                  ),
                                );
                          },
                          child: Text(context.t.playAll),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            SliverList(
              delegate: SliverChildBuilderDelegate(
                (ctx, i) {
                  final displayTracks =
                      _showAllTracks ? _tracks : _tracks.take(5).toList();
                  return TrackTile(track: displayTracks[i], queue: _tracks);
                },
                childCount: _showAllTracks
                    ? _tracks.length
                    : _tracks.length.clamp(0, 5),
              ),
            ),
            if (_tracks.length > 5)
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  child: TextButton(
                    onPressed: () =>
                        setState(() => _showAllTracks = !_showAllTracks),
                    child: Text(
                      _showAllTracks
                          ? context.t.hide
                          : context.t.showAll(_tracks.length),
                      style: const TextStyle(color: AppColors.primary),
                    ),
                  ),
                ),
              ),
          ],
          if (_albums.isNotEmpty) ...[
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 24, 16, 8),
                child: Text(
                  context.t.albums,
                  style: const TextStyle(
                    color: AppColors.textPrimary,
                    fontWeight: FontWeight.bold,
                    fontSize: 18,
                  ),
                ),
              ),
            ),
            SliverToBoxAdapter(
              child: SizedBox(
                height: 210,
                child: ListView.separated(
                  scrollDirection: Axis.horizontal,
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  itemCount: _albums.length,
                  separatorBuilder: (_, __) => const SizedBox(width: 12),
                  itemBuilder: (ctx, i) {
                    final album = _albums[i];
                    return GestureDetector(
                      onTap: () => context.push('/album/${album.id}'),
                      child: SizedBox(
                        width: 150,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Container(
                              width: 150,
                              height: 150,
                              decoration: BoxDecoration(
                                borderRadius: BorderRadius.circular(8),
                                color: AppColors.surface,
                                image: album.coverUrl != null
                                    ? DecorationImage(
                                        image: NetworkImage(album.coverUrl!),
                                        fit: BoxFit.cover,
                                      )
                                    : null,
                              ),
                              child: album.coverUrl == null
                                  ? const Icon(
                                      Icons.album_rounded,
                                      color: AppColors.textSecondary,
                                      size: 48,
                                    )
                                  : null,
                            ),
                            const SizedBox(height: 8),
                            Text(
                              album.title,
                              style: const TextStyle(
                                color: AppColors.textPrimary,
                                fontWeight: FontWeight.w500,
                                fontSize: 13,
                              ),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                            if (album.releaseYear != null)
                              Text(
                                '${album.releaseYear}',
                                style: const TextStyle(
                                  color: AppColors.textSecondary,
                                  fontSize: 12,
                                ),
                              ),
                          ],
                        ),
                      ),
                    );
                  },
                ),
              ),
            ),
          ],
          const SliverToBoxAdapter(child: SizedBox(height: 24)),
        ],
      ),
    );
  }
}
