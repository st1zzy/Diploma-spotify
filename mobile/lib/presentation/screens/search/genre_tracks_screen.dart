import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import '../../../core/di/injection.dart';
import '../../../core/i18n/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../data/models/music_models.dart';
import '../../../data/repositories/music_repository.dart';
import '../../blocs/player/player_bloc.dart';
import '../../widgets/mini_player.dart';
import '../../widgets/track_tile.dart';

class GenreTracksScreen extends StatefulWidget {
  final String genre;
  const GenreTracksScreen({super.key, required this.genre});

  @override
  State<GenreTracksScreen> createState() => _GenreTracksScreenState();
}

class _GenreTracksScreenState extends State<GenreTracksScreen> {
  bool _loading = true;
  List<TrackModel> _tracks = [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final tracks = await getIt<MusicRepository>()
          .getTracks(limit: 100, genre: widget.genre);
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

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.genre)),
      bottomNavigationBar: const ScaffoldBottomPlayerBar(),
      body: _loading
          ? const Center(
              child: CircularProgressIndicator(color: AppColors.primary),
            )
          : _tracks.isEmpty
              ? Center(
                  child: Text(
                    context.t.tracksNotFound,
                    style: const TextStyle(color: AppColors.textSecondary),
                  ),
                )
              : RefreshIndicator(
                  onRefresh: _load,
                  child: ListView.builder(
                    itemCount: _tracks.length,
                    itemBuilder: (context, index) {
                      final track = _tracks[index];
                      return TrackTile(
                        track: track,
                        queue: _tracks,
                        onTap: () {
                          context.read<PlayerBloc>().add(
                                PlayerPlayRequested(
                                  track: track,
                                  queue: _tracks,
                                ),
                              );
                        },
                      );
                    },
                  ),
                ),
    );
  }
}
