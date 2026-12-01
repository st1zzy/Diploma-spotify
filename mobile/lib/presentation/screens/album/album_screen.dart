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

class AlbumScreen extends StatefulWidget {
  final String albumId;
  const AlbumScreen({super.key, required this.albumId});

  @override
  State<AlbumScreen> createState() => _AlbumScreenState();
}

class _AlbumScreenState extends State<AlbumScreen> {
  AlbumModel? _album;
  List<TrackModel> _tracks = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final repo = getIt<MusicRepository>();
      final album = await repo.getAlbum(widget.albumId);
      final tracks = await repo.getAlbumTracks(widget.albumId);
      setState(() {
        _album = album;
        _tracks = tracks;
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
        body: const Center(child: CircularProgressIndicator(color: AppColors.primary)),
      );
    }
    if (_album == null) {
      return Scaffold(
        appBar: AppBar(),
        body: Center(child: Text(context.t.albumNotFound, style: const TextStyle(color: AppColors.textSecondary))),
      );
    }

    return Scaffold(
      bottomNavigationBar: const ScaffoldBottomPlayerBar(),
      body: CustomScrollView(
        slivers: [
          SliverAppBar(
            expandedHeight: 300,
            pinned: true,
            flexibleSpace: FlexibleSpaceBar(
              title: Text(_album!.title, style: const TextStyle(fontWeight: FontWeight.bold)),
              background: Container(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: [AppColors.primary.withValues(alpha: 0.3), AppColors.background],
                  ),
                ),
                child: Center(
                  child: Container(
                    width: 200,
                    height: 200,
                    margin: const EdgeInsets.only(top: 50),
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(16),
                      color: AppColors.surface,
                      image: _album!.coverUrl != null
                          ? DecorationImage(image: NetworkImage(_album!.coverUrl!), fit: BoxFit.cover)
                          : null,
                      boxShadow: [const BoxShadow(color: Colors.black38, blurRadius: 20, offset: Offset(0, 8))],
                    ),
                    child: _album!.coverUrl == null
                        ? const Icon(Icons.album_rounded, color: AppColors.textSecondary, size: 64)
                        : null,
                  ),
                ),
              ),
            ),
          ),
          SliverToBoxAdapter(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  GestureDetector(
                    onTap: () {
                      context.push('/artist/${_album!.artistId}');
                    },
                    child: Text(
                      _album!.artistName ?? context.t.unknownArtist,
                      style: const TextStyle(color: AppColors.primary, fontSize: 16),
                    ),
                  ),
                  if (_album!.releaseYear != null) ...[
                    const SizedBox(height: 4),
                    Text('${_album!.releaseYear}',
                        style: const TextStyle(color: AppColors.textSecondary, fontSize: 14),),
                  ],
                  const SizedBox(height: 16),
                  Row(
                    children: [
                      ElevatedButton.icon(
                        onPressed: _tracks.isNotEmpty
                            ? () {
                                context.read<PlayerBloc>().add(PlayerPlayRequested(
                                  track: _tracks.first,
                                  queue: _tracks,
                                ),);
                              }
                            : null,
                        icon: const Icon(Icons.play_arrow_rounded),
                        label: Text(context.t.play),
                      ),
                      const SizedBox(width: 12),
                      OutlinedButton.icon(
                        onPressed: _tracks.isEmpty
                            ? null
                            : () {
                                final shuffled = List<TrackModel>.from(_tracks)
                                  ..shuffle();
                                context.read<PlayerBloc>().add(
                                      PlayerPlayRequested(
                                        track: shuffled.first,
                                        queue: shuffled,
                                      ),
                                    );
                              },
                        icon: const Icon(Icons.shuffle_rounded),
                        label: Text(context.t.shuffle),
                        style: OutlinedButton.styleFrom(
                          side: const BorderSide(color: AppColors.primary),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                ],
              ),
            ),
          ),
          SliverList(
            delegate: SliverChildBuilderDelegate(
              (ctx, i) => TrackTile(
                track: _tracks[i],
                queue: _tracks,
                trailing: Text(
                  '${i + 1}',
                  style: const TextStyle(color: AppColors.textSecondary, fontSize: 14),
                ),
              ),
              childCount: _tracks.length,
            ),
          ),
          const SliverToBoxAdapter(child: SizedBox(height: 100)),
        ],
      ),
    );
  }
}
