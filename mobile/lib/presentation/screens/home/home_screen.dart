import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import '../../../core/di/injection.dart';
import '../../../core/i18n/app_strings.dart';
import '../../../data/repositories/music_repository.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/url_utils.dart';
import '../../../data/models/music_models.dart';
import '../../blocs/home/home_cubit.dart';
import '../../blocs/player/player_bloc.dart';
import '../../widgets/track_tile.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  @override
  void initState() {
    super.initState();
    // Нельзя вызывать dependOnInheritedWidget (context.read) из initState —
    // дерево ещё нестабильно; откладываем до первого кадра.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      context.read<HomeCubit>().loadHome();
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(context.t.discoverMusic),
        actions: [
          IconButton(
            icon: const Icon(Icons.smart_toy_outlined, color: AppColors.primary),
            tooltip: context.t.musicAssistant,
            onPressed: () => context.push('/chat'),
          ),
          IconButton(
            icon: const Icon(Icons.mic_rounded, color: AppColors.primary),
            tooltip: context.t.recognizeSong,
            onPressed: () => context.push('/recognition'),
          ),
        ],
      ),
      body: BlocBuilder<HomeCubit, HomeState>(
        builder: (context, state) {
          if (state.isLoading) {
            return const Center(
              child: CircularProgressIndicator(color: AppColors.primary),
            );
          }
          if (state.error != null) {
            return Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    state.error!,
                    style: const TextStyle(color: AppColors.textSecondary),
                  ),
                  const SizedBox(height: 16),
                  ElevatedButton(
                    onPressed: () => context.read<HomeCubit>().loadHome(),
                    child: Text(context.t.retry),
                  ),
                ],
              ),
            );
          }
          return RefreshIndicator(
            color: AppColors.primary,
            onRefresh: () => context.read<HomeCubit>().loadHome(),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(0, 8, 0, 100),
              children: [
                if (state.waveTracks.isNotEmpty) ...[
                  _SectionHeader(
                    title: context.t.myWave,
                    icon: Icons.waves_rounded,
                    subtitle: context.t.waveRadio,
                  ),
                  _WaveControlCard(tracks: state.waveTracks),
                  const SizedBox(height: 24),
                ],
                const _HomeFeaturedPlaylistsSection(),
                const SizedBox(height: 24),
                const _HomeGenresSection(),
                const SizedBox(height: 24),
                if (state.recommendations.isNotEmpty) ...[
                  _SectionHeader(
                    title: context.t.recommendedForYou,
                    icon: Icons.auto_awesome_rounded,
                  ),
                  _HorizontalTrackList(
                    tracks: state.recommendations,
                    queue: state.recommendations,
                  ),
                  const SizedBox(height: 24),
                ],
                if (state.moodTracks.isNotEmpty) ...[
                  _SectionHeader(
                    title: context.t.moodTracks,
                    icon: Icons.music_note_rounded,
                  ),
                  ...state.moodTracks
                      .map((t) => TrackTile(track: t, queue: state.moodTracks)),
                  const SizedBox(height: 24),
                ],
                if (state.recentTracks.isNotEmpty) ...[
                  _SectionHeader(
                    title: context.t.recentlyPlayed,
                    icon: Icons.history_rounded,
                  ),
                  _HorizontalTrackList(
                    tracks: state.recentTracks,
                    queue: state.recentTracks,
                  ),
                ],
              ],
            ),
          );
        },
      ),
    );
  }
}

/// Два готовых плейлиста (қазақ / орыс) с API `/playlists/featured`.
class _HomeFeaturedPlaylistsSection extends StatefulWidget {
  const _HomeFeaturedPlaylistsSection();

  @override
  State<_HomeFeaturedPlaylistsSection> createState() =>
      _HomeFeaturedPlaylistsSectionState();
}

class _HomeFeaturedPlaylistsSectionState
    extends State<_HomeFeaturedPlaylistsSection> {
  List<PlaylistModel>? _playlists;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final all = await getIt<MusicRepository>().getFeaturedPlaylists();
      if (!mounted) return;
      setState(() {
        _playlists = all.length > 2 ? all.take(2).toList() : all;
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
    if (_loading) {
      return const Padding(
        padding: EdgeInsets.symmetric(vertical: 24),
        child: Center(
          child: SizedBox(
            width: 24,
            height: 24,
            child: CircularProgressIndicator(
              strokeWidth: 2,
              color: AppColors.primary,
            ),
          ),
        ),
      );
    }
    final playlists = _playlists ?? [];
    if (playlists.isEmpty) return const SizedBox.shrink();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _SectionHeader(
          title: context.t.homeFeaturedHitsPlaylists,
          icon: Icons.playlist_play_rounded,
        ),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: Row(
            children: [
              for (var i = 0; i < playlists.length; i++) ...[
                if (i > 0) const SizedBox(width: 12),
                Expanded(
                  child: _HomePlaylistCard(playlist: playlists[i]),
                ),
              ],
            ],
          ),
        ),
      ],
    );
  }
}

class _HomePlaylistCard extends StatelessWidget {
  final PlaylistModel playlist;

  const _HomePlaylistCard({required this.playlist});

  @override
  Widget build(BuildContext context) {
    final cover = resolveApiUrl(playlist.coverUrl);
    return Material(
      color: Colors.transparent,
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: () => context.push('/playlist/${playlist.id}'),
        child: Ink(
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(12),
            color: AppColors.cardBackground,
            border: Border.all(color: Colors.white10),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              AspectRatio(
                aspectRatio: 1,
                child: ClipRRect(
                  borderRadius:
                      const BorderRadius.vertical(top: Radius.circular(12)),
                  child: cover != null
                      ? Image.network(
                          cover,
                          fit: BoxFit.cover,
                          errorBuilder: (_, __, ___) => const ColoredBox(
                            color: AppColors.surface,
                            child: Icon(
                              Icons.playlist_play_rounded,
                              color: AppColors.textSecondary,
                              size: 40,
                            ),
                          ),
                        )
                      : const ColoredBox(
                          color: AppColors.surface,
                          child: Icon(
                            Icons.playlist_play_rounded,
                            color: AppColors.textSecondary,
                            size: 40,
                          ),
                        ),
                ),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(10, 8, 10, 10),
                child: Text(
                  playlist.name,
                  style: const TextStyle(
                    color: AppColors.textPrimary,
                    fontWeight: FontWeight.w600,
                    fontSize: 13,
                  ),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _SectionHeader extends StatelessWidget {
  final String title;
  final IconData icon;
  final String? subtitle;

  const _SectionHeader({
    required this.title,
    required this.icon,
    this.subtitle,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, color: AppColors.primary, size: 22),
              const SizedBox(width: 8),
              Text(
                title,
                style: Theme.of(context).textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.bold,
                      color: AppColors.textPrimary,
                    ),
              ),
            ],
          ),
          if (subtitle != null) ...[
            const SizedBox(height: 4),
            Text(
              subtitle!,
              style: const TextStyle(
                color: AppColors.textSecondary,
                fontSize: 13,
              ),
            ),
          ],
        ],
      ),
    );
  }
}

int _genreSortKey(String g) {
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

class _HomeGenresSection extends StatefulWidget {
  const _HomeGenresSection();

  @override
  State<_HomeGenresSection> createState() => _HomeGenresSectionState();
}

class _HomeGenresSectionState extends State<_HomeGenresSection> {
  static const _images = {
    'Pop':
        'https://i.scdn.co/image/ab67616d0000b2737b9888dc365b8f957c63df14',
    'Hip-Hop':
        'https://i.scdn.co/image/ab67616d0000b273eab40fc794b88b9d1e012578',
    'Rock':
        'https://i.scdn.co/image/ab67616d0000b2736d67f986db26f2ea8d04af50',
    'R&B':
        'https://i.scdn.co/image/ab67616d0000b2736dee21d6cd1823e4d6231d37',
    'Electronic':
        'https://i.scdn.co/image/ab67616d0000b273f6e5ecf2ea07f1022a7c688e',
    'Indie':
        'https://i.scdn.co/image/ab67616d0000b2731715e969cebc46c3523a85b1',
    'Kazakh':
        'https://i.scdn.co/image/ab67616d0000b27387c67adaa029fc8c5f899986',
    'Jazz':
        'https://i.scdn.co/image/ab67616d0000b2732b4eef5aca260014109ce1bf',
    'Classical':
        'https://i.scdn.co/image/ab67616d0000b273051df2b036a251940d63c050',
  };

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
      g.sort((a, b) => _genreSortKey(a).compareTo(_genreSortKey(b)));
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
        padding: EdgeInsets.symmetric(vertical: 24),
        child: Center(
          child: SizedBox(
            width: 24,
            height: 24,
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

    final show = genres.take(12).toList();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _SectionHeader(
          title: context.t.browseGenres,
          icon: Icons.library_music_rounded,
        ),
        SizedBox(
          height: 88,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 16),
            itemCount: show.length,
            separatorBuilder: (_, __) => const SizedBox(width: 10),
            itemBuilder: (context, i) {
              final g = show[i];
              final url = _images[g];
              return SizedBox(
                width: 160,
                child: Material(
                  color: Colors.transparent,
                  child: InkWell(
                    borderRadius: BorderRadius.circular(12),
                    onTap: () =>
                        context.push('/genre/${Uri.encodeComponent(g)}'),
                    child: Ink(
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(12),
                        color: AppColors.surface,
                        image: url != null
                            ? DecorationImage(
                                image: NetworkImage(url),
                                fit: BoxFit.cover,
                                colorFilter: ColorFilter.mode(
                                  Colors.black.withValues(alpha: 0.45),
                                  BlendMode.darken,
                                ),
                              )
                            : null,
                      ),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 10,
                        ),
                        child: Align(
                          alignment: Alignment.centerLeft,
                          child: Text(
                            g,
                            style: const TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                      ),
                    ),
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

class _WaveControlCard extends StatelessWidget {
  final List<TrackModel> tracks;
  const _WaveControlCard({required this.tracks});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: AppColors.cardBackground,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: Colors.white10),
        ),
        child: Wrap(
          spacing: 10,
          runSpacing: 10,
          children: [
            FilledButton.icon(
              onPressed: () {
                context.read<PlayerBloc>().add(
                      PlayerPlayRequested(
                        track: tracks.first,
                        queue: tracks,
                      ),
                    );
              },
              icon: const Icon(Icons.play_arrow_rounded),
              label: Text(context.t.myWave),
            ),
            OutlinedButton.icon(
              onPressed: () => _openMoodSheet(context),
              icon: const Icon(Icons.tune_rounded),
              label: Text(
                context.t.configure,
                overflow: TextOverflow.ellipsis,
              ),
              style: OutlinedButton.styleFrom(
                side: const BorderSide(color: AppColors.primary),
              ),
            ),
          ],
        ),
      ),
    );
  }

  void _openMoodSheet(BuildContext context) {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.cardBackground,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(16)),
      ),
      builder: (_) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              _MoodChip(label: context.t.moodHappy, emoji: '😊', mood: 'happy'),
              _MoodChip(label: context.t.moodSad, emoji: '😢', mood: 'sad'),
              _MoodChip(
                label: context.t.moodEnergetic,
                emoji: '⚡',
                mood: 'energetic',
              ),
              _MoodChip(label: context.t.moodChill, emoji: '😌', mood: 'chill'),
              _MoodChip(
                label: context.t.moodRomantic,
                emoji: '❤️',
                mood: 'romantic',
              ),
              _MoodChip(label: context.t.moodDark, emoji: '🖤', mood: 'dark'),
            ],
          ),
        ),
      ),
    );
  }
}

class _HorizontalTrackList extends StatelessWidget {
  final List<TrackModel> tracks;
  final List<TrackModel> queue;

  const _HorizontalTrackList({
    required this.tracks,
    required this.queue,
  });

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 212,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 16),
        itemCount: tracks.length,
        separatorBuilder: (_, __) => const SizedBox(width: 12),
        itemBuilder: (ctx, i) => _TrackCard(
          track: tracks[i],
          onTap: () {
            ctx.read<PlayerBloc>().add(
                  PlayerPlayRequested(
                    track: tracks[i],
                    queue: queue,
                  ),
                );
          },
        ),
      ),
    );
  }
}

class _TrackCard extends StatelessWidget {
  final TrackModel track;
  final VoidCallback onTap;

  const _TrackCard({required this.track, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: SizedBox(
        width: 150,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: 150,
              height: 150,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(12),
                color: AppColors.surface,
                image: resolveApiUrl(track.coverUrl) != null
                    ? DecorationImage(
                        image: NetworkImage(resolveApiUrl(track.coverUrl)!),
                        fit: BoxFit.cover,
                      )
                    : null,
              ),
              child: resolveApiUrl(track.coverUrl) == null
                  ? const Icon(
                      Icons.music_note_rounded,
                      color: AppColors.textSecondary,
                      size: 48,
                    )
                  : null,
            ),
            const SizedBox(height: 8),
            Text(
              track.title,
              style: const TextStyle(
                color: AppColors.textPrimary,
                fontWeight: FontWeight.w500,
                fontSize: 13,
              ),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
            Text(
              track.artistName ?? '',
              style:
                  const TextStyle(color: AppColors.textSecondary, fontSize: 12),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ],
        ),
      ),
    );
  }
}

class _MoodChip extends StatelessWidget {
  final String label;
  final String emoji;
  final String mood;

  const _MoodChip({
    required this.label,
    required this.emoji,
    required this.mood,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(right: 8),
      child: ActionChip(
        avatar: Text(emoji, style: const TextStyle(fontSize: 16)),
        label: Text(label),
        labelStyle: const TextStyle(color: AppColors.textPrimary, fontSize: 13),
        backgroundColor: AppColors.surface,
        side: BorderSide.none,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        onPressed: () {
          context.read<HomeCubit>().changeMood(mood);
          Navigator.of(context).pop();
        },
      ),
    );
  }
}
