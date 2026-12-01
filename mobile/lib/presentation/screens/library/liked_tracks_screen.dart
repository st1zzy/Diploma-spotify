import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import '../../../core/di/injection.dart';
import '../../../core/events/library_refresh_bus.dart';
import '../../../core/i18n/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../data/models/music_models.dart';
import '../../../data/repositories/music_repository.dart';
import '../../blocs/player/player_bloc.dart';
import '../../widgets/track_tile.dart';

class LikedTracksScreen extends StatefulWidget {
  const LikedTracksScreen({super.key});

  @override
  State<LikedTracksScreen> createState() => _LikedTracksScreenState();
}

class _LikedTracksScreenState extends State<LikedTracksScreen> {
  final MusicRepository _repository = getIt<MusicRepository>();
  List<TrackModel> _tracks = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final tracks = await _repository.getLikedTracks();
      if (!mounted) return;
      setState(() {
        _tracks = tracks;
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _loading = false);
    }
  }

  Future<void> _remove(TrackModel track) async {
    final prev = List<TrackModel>.from(_tracks);
    setState(() {
      _tracks = _tracks.where((t) => t.id != track.id).toList(growable: false);
    });
    try {
      await _repository.unlikeTrack(track.id);
      getIt<LibraryRefreshBus>().notify();
    } catch (_) {
      if (!mounted) return;
      setState(() => _tracks = prev);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(context.t.likedSongs),
        actions: [
          if (_tracks.isNotEmpty)
            IconButton(
              icon: const Icon(Icons.play_arrow_rounded),
              tooltip: context.t.play,
              onPressed: () {
                context.read<PlayerBloc>().add(
                      PlayerPlayRequested(
                        track: _tracks.first,
                        queue: _tracks,
                      ),
                    );
              },
            ),
        ],
      ),
      body: _loading
          ? const Center(
              child: CircularProgressIndicator(color: AppColors.primary),
            )
          : _tracks.isEmpty
              ? Center(
                  child: Text(
                    context.t.noLikedTracks,
                    style: const TextStyle(color: AppColors.textSecondary),
                  ),
                )
              : ListView.builder(
                  itemCount: _tracks.length,
                  itemBuilder: (ctx, i) {
                    final track = _tracks[i];
                    return Dismissible(
                      key: Key('liked-${track.id}'),
                      direction: DismissDirection.endToStart,
                      background: Container(
                        color: AppColors.error,
                        alignment: Alignment.centerRight,
                        padding: const EdgeInsets.only(right: 20),
                        child: const Icon(
                          Icons.favorite_border_rounded,
                          color: Colors.white,
                        ),
                      ),
                      onDismissed: (_) => _remove(track),
                      child: TrackTile(
                        track: track,
                        queue: _tracks,
                        trailing: PopupMenuButton<String>(
                          icon: const Icon(
                            Icons.more_horiz_rounded,
                            color: AppColors.textSecondary,
                          ),
                          color: AppColors.cardBackground,
                          onSelected: (value) {
                            if (value == 'track') {
                              context.push('/track/${track.id}');
                            } else if (value == 'artist' &&
                                track.artistId.isNotEmpty) {
                              context.push('/artist/${track.artistId}');
                            } else if (value == 'album' &&
                                track.albumId != null &&
                                track.albumId!.isNotEmpty) {
                              context.push('/album/${track.albumId}');
                            }
                          },
                          itemBuilder: (_) => [
                            PopupMenuItem(
                              value: 'track',
                              child: Text(context.t.details),
                            ),
                            PopupMenuItem(
                              value: 'artist',
                              child: Text(context.t.tabArtists),
                            ),
                            if (track.albumId != null &&
                                track.albumId!.isNotEmpty)
                              PopupMenuItem(
                                value: 'album',
                                child: Text(context.t.tabAlbums),
                              ),
                          ],
                        ),
                      ),
                    );
                  },
                ),
    );
  }
}
