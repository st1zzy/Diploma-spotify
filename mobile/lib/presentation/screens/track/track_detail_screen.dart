import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import '../../../core/i18n/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../data/models/music_models.dart';
import '../../../data/repositories/music_repository.dart';
import '../../../core/di/injection.dart';
import '../../../core/events/library_refresh_bus.dart';
import '../../../core/utils/auth_guard.dart';
import '../../../core/utils/url_utils.dart';
import '../../blocs/player/player_bloc.dart';

class TrackDetailScreen extends StatefulWidget {
  final String trackId;
  final bool asSheet;

  const TrackDetailScreen({
    super.key,
    required this.trackId,
    this.asSheet = false,
  });

  @override
  State<TrackDetailScreen> createState() => _TrackDetailScreenState();
}

Duration _effectiveLyricsPosition(Duration position, int syncOffsetMs) {
  final ms = position.inMilliseconds - syncOffsetMs;
  return Duration(milliseconds: ms < 0 ? 0 : ms);
}

class _TrackDetailScreenState extends State<TrackDetailScreen> {
  TrackModel? _track;
  LyricsModel? _lyrics;
  bool _loadingTrack = true;
  bool _loadingLyrics = false;
  bool _isLiked = false;

  /// Full-screen lyrics (karaoke). Back closes this first, not the route.
  bool _karaokeMode = false;

  @override
  void initState() {
    super.initState();
    _loadData(widget.trackId);
  }

  Future<void> _loadData(String trackId, {TrackModel? prefetchedTrack}) async {
    if (mounted) {
      setState(() {
        _loadingTrack = true;
        _loadingLyrics = true;
        _lyrics = null;
      });
    }

    try {
      final repo = getIt<MusicRepository>();
      final track = prefetchedTrack ?? await repo.getTrack(trackId);
      setState(() {
        _track = track;
        _loadingTrack = false;
      });

      // Check liked status
      try {
        final likedTracks = await repo.getLikedTracks();
        if (mounted) {
          setState(() => _isLiked = likedTracks.any((t) => t.id == track.id));
        }
      } catch (_) {}

      LyricsModel? lyrics;

      try {
        lyrics = await repo.getLyrics(track.id);
      } catch (_) {}

      if (mounted) {
        setState(() {
          _lyrics = lyrics;
          _loadingLyrics = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loadingTrack = false;
          _loadingLyrics = false;
        });
      }
    }
  }

  void _navigateToDetailsPath(String path) {
    if (widget.asSheet) {
      final router = GoRouter.of(context);
      Navigator.of(context).pop();
      Future<void>.microtask(() => router.push(path));
      return;
    }
    context.push(path);
  }

  void _showAddToPlaylistDialog(BuildContext context) async {
    final allowed = await ensureAuthenticated(
      context,
      message: context.t.signInToManagePlaylists,
    );
    if (!allowed) return;

    final repo = getIt<MusicRepository>();
    List<PlaylistModel> playlists = [];
    try {
      playlists = await repo.getPlaylists();
    } catch (_) {}

    if (!context.mounted) return;

    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.cardBackground,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(16)),
      ),
      builder: (ctx) {
        final createController = TextEditingController();
        return StatefulBuilder(
          builder: (ctx, setModalState) => Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  context.t.addToPlaylist,
                  style: const TextStyle(
                    color: AppColors.textPrimary,
                    fontSize: 18,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 16),
                // Create new playlist
                ListTile(
                  leading:
                      const Icon(Icons.add_rounded, color: AppColors.primary),
                  title: Text(
                    context.t.createNewPlaylist,
                    style: const TextStyle(color: AppColors.primary),
                  ),
                  onTap: () {
                    Navigator.pop(ctx);
                    showDialog(
                      context: context,
                      builder: (dlgCtx) => AlertDialog(
                        backgroundColor: AppColors.cardBackground,
                        title: Text(
                          context.t.newPlaylist,
                          style: const TextStyle(color: AppColors.textPrimary),
                        ),
                        content: TextField(
                          controller: createController,
                          style: const TextStyle(color: AppColors.textPrimary),
                          decoration: InputDecoration(
                            hintText: context.t.playlistName,
                            filled: true,
                            fillColor: AppColors.surface,
                          ),
                          autofocus: true,
                        ),
                        actions: [
                          TextButton(
                            onPressed: () => Navigator.pop(dlgCtx),
                            child: Text(context.t.cancel),
                          ),
                          ElevatedButton(
                            onPressed: () async {
                              if (createController.text.trim().isNotEmpty) {
                                try {
                                  final pl = await repo.createPlaylist(
                                    createController.text.trim(),
                                  );
                                  await repo.addTrackToPlaylist(
                                    pl.id,
                                    _track!.id,
                                  );
                                  getIt<LibraryRefreshBus>().notify();
                                  if (dlgCtx.mounted) Navigator.pop(dlgCtx);
                                  if (!context.mounted) return;
                                  ScaffoldMessenger.of(context).showSnackBar(
                                    SnackBar(
                                      content: Text(
                                        context.t.addedToPlaylist(pl.name),
                                      ),
                                      backgroundColor: AppColors.primary,
                                    ),
                                  );
                                } catch (e) {
                                  if (dlgCtx.mounted) Navigator.pop(dlgCtx);
                                }
                              }
                            },
                            child: Text(context.t.createAndAdd),
                          ),
                        ],
                      ),
                    );
                  },
                ),
                const Divider(color: AppColors.surface),
                // Existing playlists
                if (playlists.isEmpty)
                  Padding(
                    padding: const EdgeInsets.all(16),
                    child: Text(
                      context.t.noPlaylistsYet,
                      style: const TextStyle(color: AppColors.textSecondary),
                    ),
                  )
                else
                  ...playlists.map(
                    (pl) => ListTile(
                      leading: const Icon(
                        Icons.playlist_play_rounded,
                        color: AppColors.textSecondary,
                      ),
                      title: Text(
                        pl.name,
                        style: const TextStyle(color: AppColors.textPrimary),
                      ),
                      subtitle: Text(
                        context.t.trackCount(pl.trackCount),
                        style: const TextStyle(
                          color: AppColors.textSecondary,
                          fontSize: 12,
                        ),
                      ),
                      onTap: () async {
                        try {
                          await repo.addTrackToPlaylist(pl.id, _track!.id);
                          getIt<LibraryRefreshBus>().notify();
                          if (ctx.mounted) Navigator.pop(ctx);
                          if (!context.mounted) return;
                          ScaffoldMessenger.of(context).showSnackBar(
                            SnackBar(
                              content: Text(context.t.addedToPlaylist(pl.name)),
                              backgroundColor: AppColors.primary,
                            ),
                          );
                        } catch (e) {
                          if (ctx.mounted) Navigator.pop(ctx);
                          if (!context.mounted) return;
                          ScaffoldMessenger.of(context).showSnackBar(
                            SnackBar(
                              content: Text(context.t.alreadyInPlaylist),
                              backgroundColor: AppColors.error,
                            ),
                          );
                        }
                      },
                    ),
                  ),
              ],
            ),
          ),
        );
      },
    );
  }

  @override
  void dispose() {
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (_loadingTrack) {
      return Scaffold(
        appBar: AppBar(),
        body: const Center(
          child: CircularProgressIndicator(color: AppColors.primary),
        ),
      );
    }
    if (_track == null) {
      return Scaffold(
        appBar: AppBar(),
        body: Center(
          child: Text(
            context.t.trackNotFound,
            style: const TextStyle(color: AppColors.textSecondary),
          ),
        ),
      );
    }

    return BlocConsumer<PlayerBloc, PlayerState>(
      listenWhen: (previous, current) =>
          previous.currentTrack?.id != current.currentTrack?.id &&
          current.currentTrack != null,
      listener: (context, playerState) {
        if (!context.mounted) return;
        final currentTrack = playerState.currentTrack;
        if (currentTrack != null && currentTrack.id != _track?.id) {
          _loadData(currentTrack.id, prefetchedTrack: currentTrack);
        }
      },
      builder: (context, playerState) {
        final displayTrack = playerState.currentTrack ?? _track!;
        final isCurrentTrack = playerState.currentTrack?.id == displayTrack.id;
        final isPlaying = isCurrentTrack && playerState.isPlaying;
        final currentPosition =
            isCurrentTrack ? playerState.position : Duration.zero;
        final syncOff = _lyrics?.syncOffsetMs ?? 0;
        final lyricsEffective =
            _effectiveLyricsPosition(currentPosition, syncOff);
        final hasNext = playerState.queue.isNotEmpty &&
            playerState.currentIndex < playerState.queue.length - 1;
        final nextTrack =
            hasNext ? playerState.queue[playerState.currentIndex + 1] : null;
        final w = MediaQuery.sizeOf(context).width;
        final artSize = (w * 0.74).clamp(220.0, 300.0);
        final timedCount = _TimedLyricLine.parse(_lyrics?.syncedLyrics).length;
        final resolvedCover = resolveApiUrl(displayTrack.coverUrl);
        final resolvedArtistAvatar =
            resolveApiUrl(displayTrack.artist?.imageUrl);
        final backgroundImage = resolvedCover ?? resolvedArtistAvatar;

        return PopScope(
          canPop: !_karaokeMode,
          onPopInvokedWithResult: (didPop, result) {
            if (!didPop && _karaokeMode) {
              setState(() => _karaokeMode = false);
            }
          },
          child: Scaffold(
            backgroundColor: AppColors.background,
            bottomNavigationBar: SafeArea(
              top: false,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (_lyrics != null &&
                      timedCount >= 2 &&
                      !_karaokeMode &&
                      !_loadingLyrics)
                    _LyricsPeekBar(
                      lyrics: _lyrics!,
                      effectivePosition: lyricsEffective,
                      onExpand: () => setState(() => _karaokeMode = true),
                    ),
                ],
              ),
            ),
            body: Stack(
              children: [
                CustomScrollView(
                  slivers: [
                    SliverAppBar(
                      expandedHeight: 420,
                      pinned: true,
                      leading: Container(
                        margin: const EdgeInsets.all(8),
                        decoration: BoxDecoration(
                          color: Colors.black38,
                          borderRadius: BorderRadius.circular(20),
                        ),
                        child: IconButton(
                          icon: Icon(
                            widget.asSheet
                                ? Icons.expand_more_rounded
                                : Icons.arrow_back_rounded,
                            color: AppColors.textPrimary,
                          ),
                          onPressed: () {
                            if (_karaokeMode) {
                              setState(() => _karaokeMode = false);
                              return;
                            }
                            context.pop();
                          },
                        ),
                      ),
                      flexibleSpace: FlexibleSpaceBar(
                        background: Container(
                          decoration: BoxDecoration(
                            image: backgroundImage != null
                                ? DecorationImage(
                                    image: NetworkImage(backgroundImage),
                                    fit: BoxFit.cover,
                                    colorFilter: ColorFilter.mode(
                                      Colors.black.withValues(alpha: 0.45),
                                      BlendMode.darken,
                                    ),
                                  )
                                : null,
                            gradient: LinearGradient(
                              begin: Alignment.topCenter,
                              end: Alignment.bottomCenter,
                              colors: [
                                AppColors.primary.withValues(alpha: 0.26),
                                AppColors.background,
                              ],
                            ),
                          ),
                          child: Center(
                            child: ConstrainedBox(
                              constraints: const BoxConstraints(maxWidth: 360),
                              child: Container(
                                width: artSize,
                                height: artSize,
                                margin: const EdgeInsets.only(top: 56),
                                decoration: BoxDecoration(
                                  borderRadius: BorderRadius.circular(18),
                                  color: AppColors.surface,
                                  image: resolvedCover != null
                                      ? DecorationImage(
                                          image: NetworkImage(resolvedCover),
                                          fit: BoxFit.cover,
                                        )
                                      : null,
                                  boxShadow: const [
                                    BoxShadow(
                                      color: Colors.black38,
                                      blurRadius: 24,
                                      offset: Offset(0, 10),
                                    ),
                                  ],
                                ),
                                child: resolvedCover == null
                                    ? Icon(
                                        Icons.music_note_rounded,
                                        color: AppColors.textSecondary,
                                        size: artSize * 0.22,
                                      )
                                    : null,
                              ),
                            ),
                          ),
                        ),
                      ),
                    ),
                    SliverToBoxAdapter(
                      child: Align(
                        alignment: Alignment.topCenter,
                        child: ConstrainedBox(
                          constraints: const BoxConstraints(maxWidth: 460),
                          child: Padding(
                            padding: const EdgeInsets.all(20),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  displayTrack.title,
                                  style: Theme.of(context)
                                      .textTheme
                                      .headlineSmall
                                      ?.copyWith(
                                        color: AppColors.textPrimary,
                                        fontWeight: FontWeight.bold,
                                      ),
                                ),
                                const SizedBox(height: 4),
                                GestureDetector(
                                  onTap: () {
                                    final targetPath =
                                        '/artist/${displayTrack.artistId}';
                                    _navigateToDetailsPath(targetPath);
                                  },
                                  child: Text(
                                    displayTrack.artistName ??
                                        context.t.unknownArtist,
                                    style: const TextStyle(
                                      color: AppColors.primary,
                                      fontSize: 16,
                                    ),
                                  ),
                                ),
                                if (displayTrack.albumId != null &&
                                    displayTrack.albumId!.isNotEmpty)
                                  Padding(
                                    padding: const EdgeInsets.only(top: 6),
                                    child: InkWell(
                                      borderRadius: BorderRadius.circular(12),
                                      onTap: () => _navigateToDetailsPath(
                                        '/album/${displayTrack.albumId}',
                                      ),
                                      child: Container(
                                        padding: const EdgeInsets.symmetric(
                                          horizontal: 10,
                                          vertical: 6,
                                        ),
                                        decoration: BoxDecoration(
                                          color: AppColors.surface,
                                          borderRadius:
                                              BorderRadius.circular(12),
                                        ),
                                        child: Text(
                                          displayTrack.album?.title ??
                                              context.t.tabAlbums,
                                          style: const TextStyle(
                                            color: AppColors.textSecondary,
                                            fontSize: 12,
                                            fontWeight: FontWeight.w600,
                                          ),
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                        ),
                                      ),
                                    ),
                                  ),
                                if (nextTrack != null) ...[
                                  const SizedBox(height: 6),
                                  Text(
                                    '${context.t.next}: ${nextTrack.title}',
                                    style: const TextStyle(
                                      color: AppColors.textSecondary,
                                      fontSize: 13,
                                    ),
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ],
                                const SizedBox(height: 12),

                                // Track info chips (duration shown on progress row only)
                                Wrap(
                                  spacing: 8,
                                  runSpacing: 8,
                                  children: [
                                    if (displayTrack.genre != null)
                                      _InfoChip(
                                        icon: Icons.category_rounded,
                                        label: displayTrack.genre!,
                                      ),
                                    if (displayTrack.bpm != null)
                                      _InfoChip(
                                        icon: Icons.speed_rounded,
                                        label: context.t.bpmValue(
                                          displayTrack.bpm!.toInt(),
                                        ),
                                      ),
                                    if (displayTrack.popularity > 0)
                                      _InfoChip(
                                        icon: Icons.trending_up_rounded,
                                        label: context.t.popularity(
                                          displayTrack.popularity,
                                        ),
                                      ),
                                  ],
                                ),
                                const SizedBox(height: 20),

                                // Playback controls
                                Row(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  children: [
                                    IconButton(
                                      icon: Icon(
                                        _isLiked
                                            ? Icons.favorite_rounded
                                            : Icons.favorite_border_rounded,
                                        color: _isLiked
                                            ? AppColors.error
                                            : AppColors.textSecondary,
                                      ),
                                      iconSize: 28,
                                      onPressed: () async {
                                        final allowed =
                                            await ensureAuthenticated(
                                          context,
                                          message:
                                              context.t.signInToManagePlaylists,
                                        );
                                        if (!allowed) return;
                                        final repo = getIt<MusicRepository>();
                                        try {
                                          if (_isLiked) {
                                            await repo
                                                .unlikeTrack(displayTrack.id);
                                            setState(() => _isLiked = false);
                                          } else {
                                            await repo
                                                .likeTrack(displayTrack.id);
                                            setState(() => _isLiked = true);
                                          }
                                          getIt<LibraryRefreshBus>().notify();
                                        } catch (_) {}
                                      },
                                    ),
                                    const SizedBox(width: 16),
                                    IconButton(
                                      icon: const Icon(
                                        Icons.skip_previous_rounded,
                                        color: AppColors.textPrimary,
                                      ),
                                      iconSize: 36,
                                      onPressed: () => context
                                          .read<PlayerBloc>()
                                          .add(PlayerPreviousRequested()),
                                    ),
                                    const SizedBox(width: 8),
                                    Container(
                                      decoration: const BoxDecoration(
                                        shape: BoxShape.circle,
                                        color: AppColors.primary,
                                      ),
                                      child: IconButton(
                                        icon: Icon(
                                          isPlaying
                                              ? Icons.pause_rounded
                                              : Icons.play_arrow_rounded,
                                          color: Colors.white,
                                        ),
                                        iconSize: 40,
                                        onPressed: () {
                                          if (isPlaying) {
                                            context
                                                .read<PlayerBloc>()
                                                .add(PlayerPauseRequested());
                                          } else if (isCurrentTrack) {
                                            context
                                                .read<PlayerBloc>()
                                                .add(PlayerResumeRequested());
                                          } else {
                                            final queue =
                                                playerState.queue.isEmpty
                                                    ? <TrackModel>[displayTrack]
                                                    : <TrackModel>[
                                                        ...playerState.queue,
                                                      ];
                                            if (!queue.any(
                                              (item) =>
                                                  item.id == displayTrack.id,
                                            )) {
                                              queue.add(displayTrack);
                                            }
                                            context.read<PlayerBloc>().add(
                                                  PlayerPlayRequested(
                                                    track: displayTrack,
                                                    queue: queue,
                                                  ),
                                                );
                                          }
                                        },
                                      ),
                                    ),
                                    const SizedBox(width: 8),
                                    IconButton(
                                      icon: const Icon(
                                        Icons.skip_next_rounded,
                                        color: AppColors.textPrimary,
                                      ),
                                      iconSize: 36,
                                      onPressed: () => context
                                          .read<PlayerBloc>()
                                          .add(PlayerNextRequested()),
                                    ),
                                    const SizedBox(width: 16),
                                    IconButton(
                                      icon: const Icon(
                                        Icons.playlist_add_rounded,
                                        color: AppColors.textSecondary,
                                      ),
                                      iconSize: 28,
                                      onPressed: () =>
                                          _showAddToPlaylistDialog(context),
                                    ),
                                  ],
                                ),

                                // Progress bar
                                if (isCurrentTrack) ...[
                                  const SizedBox(height: 16),
                                  SliderTheme(
                                    data: const SliderThemeData(
                                      thumbShape: RoundSliderThumbShape(
                                        enabledThumbRadius: 6,
                                      ),
                                      overlayShape: RoundSliderOverlayShape(
                                        overlayRadius: 14,
                                      ),
                                      activeTrackColor: AppColors.primary,
                                      inactiveTrackColor: Colors.white12,
                                      thumbColor: AppColors.primary,
                                    ),
                                    child: Slider(
                                      value: playerState.position.inMilliseconds
                                          .toDouble(),
                                      max: playerState.duration.inMilliseconds
                                          .toDouble()
                                          .clamp(1, double.infinity),
                                      onChanged: (v) {
                                        context.read<PlayerBloc>().add(
                                              PlayerSeekRequested(
                                                Duration(
                                                  milliseconds: v.toInt(),
                                                ),
                                              ),
                                            );
                                      },
                                    ),
                                  ),
                                  Padding(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 4,
                                    ),
                                    child: Row(
                                      mainAxisAlignment:
                                          MainAxisAlignment.spaceBetween,
                                      children: [
                                        Text(
                                          _formatDuration(playerState.position),
                                          style: const TextStyle(
                                            color: AppColors.textSecondary,
                                            fontSize: 12,
                                          ),
                                        ),
                                        Text(
                                          _formatDuration(playerState.duration),
                                          style: const TextStyle(
                                            color: AppColors.textSecondary,
                                            fontSize: 12,
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ],

                                const SizedBox(height: 16),
                                if (_loadingLyrics)
                                  const Center(
                                    child: Padding(
                                      padding:
                                          EdgeInsets.symmetric(vertical: 24),
                                      child: CircularProgressIndicator(
                                        color: AppColors.primary,
                                      ),
                                    ),
                                  )
                                else if (_lyrics != null && timedCount < 2)
                                  Padding(
                                    padding: const EdgeInsets.only(top: 4),
                                    child: Text(
                                      _plainLyricsFromModel(_lyrics!),
                                      textAlign: TextAlign.center,
                                      style: const TextStyle(
                                        color: AppColors.textSecondary,
                                        fontSize: 15,
                                        height: 1.65,
                                      ),
                                    ),
                                  )
                                else if (_lyrics == null)
                                  Padding(
                                    padding: const EdgeInsets.symmetric(
                                      vertical: 16,
                                    ),
                                    child: Text(
                                      context.t.noLyricsAvailable,
                                      textAlign: TextAlign.center,
                                      style: const TextStyle(
                                        color: AppColors.textSecondary,
                                      ),
                                    ),
                                  ),
                                const SizedBox(height: 32),
                              ],
                            ),
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
                if (_karaokeMode && _lyrics != null)
                  _KaraokeLyricsOverlay(
                    lyrics: _lyrics!,
                    syncOffsetMs: syncOff,
                    onClose: () => setState(() => _karaokeMode = false),
                  ),
              ],
            ),
          ),
        );
      },
    );
  }

  String _plainLyricsFromModel(LyricsModel value) {
    final plain = value.text.replaceAll('\r\n', '\n').trim();
    final syncedRaw = value.syncedLyrics?.replaceAll('\r\n', '\n').trim() ?? '';
    final syncedWithoutTimestamps = syncedRaw
        .replaceAll(RegExp(r'\[[0-9:.]+\]'), '')
        .replaceAll(RegExp(r'\n{3,}'), '\n\n')
        .trim();

    if (syncedWithoutTimestamps.isNotEmpty &&
        syncedWithoutTimestamps.length > plain.length) {
      return syncedWithoutTimestamps;
    }
    if (plain.isNotEmpty) {
      return plain;
    }
    return syncedWithoutTimestamps;
  }

  String _formatDuration(Duration d) {
    final min = d.inMinutes;
    final sec = d.inSeconds % 60;
    return '$min:${sec.toString().padLeft(2, '0')}';
  }
}

/// Spotify-style compact lyrics strip above the mini player; tap opens karaoke.
class _LyricsPeekBar extends StatelessWidget {
  final LyricsModel lyrics;
  final Duration effectivePosition;
  final VoidCallback onExpand;

  const _LyricsPeekBar({
    required this.lyrics,
    required this.effectivePosition,
    required this.onExpand,
  });

  @override
  Widget build(BuildContext context) {
    final lines = _TimedLyricLine.parse(lyrics.syncedLyrics);
    if (lines.length < 2) {
      return const SizedBox.shrink();
    }
    final idx = _peekActiveIndex(lines, effectivePosition);
    final current = idx >= 0 && idx < lines.length ? lines[idx] : null;
    final next = idx >= 0 && idx < lines.length - 1 ? lines[idx + 1] : null;

    return Material(
      color: AppColors.cardBackground,
      elevation: 6,
      shadowColor: Colors.black54,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(14)),
        side: BorderSide(color: Colors.white10),
      ),
      child: InkWell(
        onTap: onExpand,
        borderRadius: const BorderRadius.vertical(top: Radius.circular(14)),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 10, 10, 12),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      context.t.lyricsSection,
                      style: const TextStyle(
                        color: AppColors.primary,
                        fontSize: 10,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 0.85,
                      ),
                    ),
                    const SizedBox(height: 6),
                    if (current != null)
                      Text(
                        current.text,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          color: AppColors.textPrimary,
                          fontSize: 15,
                          fontWeight: FontWeight.w600,
                          height: 1.35,
                        ),
                      ),
                    if (next != null) ...[
                      const SizedBox(height: 4),
                      Text(
                        next.text,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          color: AppColors.textSecondary.withValues(alpha: 0.9),
                          fontSize: 13,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              const SizedBox(width: 6),
              const Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(Icons.mic_rounded, color: AppColors.primary, size: 22),
                  Icon(
                    Icons.keyboard_arrow_up_rounded,
                    color: AppColors.textSecondary,
                    size: 20,
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  static int _peekActiveIndex(List<_TimedLyricLine> lines, Duration position) {
    if (lines.isEmpty) {
      return -1;
    }
    var active = 0;
    for (var i = 0; i < lines.length; i++) {
      if (lines[i].timestamp <= position) {
        active = i;
      } else {
        break;
      }
    }
    return active;
  }
}

class _SyncedLyricsView extends StatefulWidget {
  final List<_TimedLyricLine> lines;

  /// Playback time on the LRC timeline (real position minus sync offset).
  final Duration effectivePosition;
  final bool isPlaying;
  final ValueChanged<Duration>? onLineTap;

  /// Where the active line sits in the viewport (higher = lower on screen).
  final double scrollAlignment;

  const _SyncedLyricsView({
    required this.lines,
    required this.effectivePosition,
    required this.isPlaying,
    this.onLineTap,
    this.scrollAlignment = 0.38,
  });

  @override
  State<_SyncedLyricsView> createState() => _SyncedLyricsViewState();
}

class _SyncedLyricsViewState extends State<_SyncedLyricsView> {
  int _lastHighlightedIndex = -1;
  final Map<int, GlobalKey> _lineKeys = <int, GlobalKey>{};

  @override
  void didUpdateWidget(covariant _SyncedLyricsView oldWidget) {
    super.didUpdateWidget(oldWidget);
    final currentIndex =
        _findActiveLineIndex(widget.lines, widget.effectivePosition);
    if (currentIndex != _lastHighlightedIndex && currentIndex >= 0) {
      _lastHighlightedIndex = currentIndex;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) return;
        _scrollToLine(currentIndex);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final activeIndex =
        _findActiveLineIndex(widget.lines, widget.effectivePosition);
    final topPad = MediaQuery.sizeOf(context).height * 0.12;

    return ListView.builder(
      padding: EdgeInsets.fromLTRB(20, topPad, 20, 120),
      itemCount: widget.lines.length,
      itemBuilder: (context, index) {
        final line = widget.lines[index];
        final isActive = index == activeIndex;
        final distance = (index - activeIndex).abs();
        final textOpacity = isActive
            ? 1.0
            : (distance == 1 ? 0.8 : (distance == 2 ? 0.62 : 0.45));

        final tile = Container(
          key: _lineKeys.putIfAbsent(index, GlobalKey.new),
          margin: const EdgeInsets.symmetric(vertical: 4),
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          decoration: BoxDecoration(
            color: isActive
                ? AppColors.primary.withValues(alpha: 0.16)
                : Colors.transparent,
            borderRadius: BorderRadius.circular(12),
          ),
          child: AnimatedDefaultTextStyle(
            duration: const Duration(milliseconds: 260),
            curve: Curves.easeOutCubic,
            style: TextStyle(
              color: isActive
                  ? AppColors.primary
                  : AppColors.textPrimary.withValues(alpha: textOpacity),
              fontSize: isActive ? 20 : 18,
              fontWeight: isActive ? FontWeight.w700 : FontWeight.w500,
              height: 1.45,
            ),
            child: Text(line.text, textAlign: TextAlign.center),
          ),
        );

        if (widget.onLineTap == null) {
          return tile;
        }

        return Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: () => widget.onLineTap!(line.timestamp),
            borderRadius: BorderRadius.circular(12),
            child: tile,
          ),
        );
      },
    );
  }

  int _findActiveLineIndex(List<_TimedLyricLine> lines, Duration position) {
    if (lines.isEmpty) {
      return -1;
    }
    var active = 0;
    for (var i = 0; i < lines.length; i++) {
      if (lines[i].timestamp <= position) {
        active = i;
      } else {
        break;
      }
    }
    return active;
  }

  void _scrollToLine(int index) {
    final contextForLine = _lineKeys[index]?.currentContext;
    if (contextForLine == null || !contextForLine.mounted) {
      return;
    }

    Scrollable.ensureVisible(
      contextForLine,
      duration: widget.isPlaying
          ? const Duration(milliseconds: 360)
          : const Duration(milliseconds: 180),
      curve: Curves.easeOutCubic,
      alignment: widget.scrollAlignment,
    );
  }
}

class _TimedLyricLine {
  final Duration timestamp;
  final String text;

  const _TimedLyricLine({
    required this.timestamp,
    required this.text,
  });

  static List<_TimedLyricLine> parse(String? rawLyrics) {
    if (rawLyrics == null || rawLyrics.trim().isEmpty) {
      return const [];
    }

    // Support both dot and comma decimals: [01:23.45] and [01:23,45].
    final timestampPattern =
        RegExp(r'\[(\d{1,2}):(\d{2})(?:[.:,](\d{1,3}))?\]');
    final result = <_TimedLyricLine>[];

    for (final row in rawLyrics.replaceAll('\r\n', '\n').split('\n')) {
      final matches = timestampPattern.allMatches(row).toList();
      if (matches.isEmpty) {
        continue;
      }

      final text = row.replaceAll(timestampPattern, '').trim();
      if (text.isEmpty) {
        continue;
      }

      for (final match in matches) {
        final minutes = int.tryParse(match.group(1) ?? '') ?? 0;
        final seconds = int.tryParse(match.group(2) ?? '') ?? 0;
        final fraction = _parseMilliseconds(match.group(3));
        result.add(
          _TimedLyricLine(
            timestamp: Duration(
              minutes: minutes,
              seconds: seconds,
              milliseconds: fraction,
            ),
            text: text,
          ),
        );
      }
    }

    result.sort((a, b) => a.timestamp.compareTo(b.timestamp));
    return result;
  }

  static int _parseMilliseconds(String? value) {
    if (value == null || value.isEmpty) {
      return 0;
    }
    if (value.length == 1) {
      return int.parse(value) * 100;
    }
    if (value.length == 2) {
      return int.parse(value) * 10;
    }
    return int.parse(value.substring(0, 3));
  }
}

/// Full-screen synced lyrics; system back / toolbar close returns to player, not route pop.
class _KaraokeLyricsOverlay extends StatelessWidget {
  final LyricsModel lyrics;
  final int syncOffsetMs;
  final VoidCallback onClose;

  const _KaraokeLyricsOverlay({
    required this.lyrics,
    required this.syncOffsetMs,
    required this.onClose,
  });

  @override
  Widget build(BuildContext context) {
    final timedLines = _TimedLyricLine.parse(lyrics.syncedLyrics);
    if (timedLines.length < 2) {
      return const SizedBox.shrink();
    }

    return Positioned.fill(
      child: Material(
        color: AppColors.background,
        child: SafeArea(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
                child: Row(
                  children: [
                    IconButton(
                      icon: const Icon(
                        Icons.expand_more_rounded,
                        size: 32,
                        color: AppColors.textPrimary,
                      ),
                      tooltip: context.t.backToPlayer,
                      onPressed: onClose,
                    ),
                    Expanded(
                      child: Text(
                        context.t.karaoke,
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          color: AppColors.textPrimary,
                          fontSize: 17,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                    const SizedBox(width: 48),
                  ],
                ),
              ),
              Expanded(
                child: BlocBuilder<PlayerBloc, PlayerState>(
                  builder: (context, state) {
                    final isCurrent = state.currentTrack?.id == lyrics.trackId;
                    final pos = isCurrent ? state.position : Duration.zero;
                    final playing = isCurrent && state.isPlaying;
                    final eff = _effectiveLyricsPosition(pos, syncOffsetMs);
                    return _SyncedLyricsView(
                      lines: timedLines,
                      effectivePosition: eff,
                      isPlaying: playing,
                      scrollAlignment: 0.68,
                      onLineTap: isCurrent
                          ? (lrc) => context.read<PlayerBloc>().add(
                                PlayerSeekRequested(
                                  Duration(
                                    milliseconds:
                                        lrc.inMilliseconds + syncOffsetMs,
                                  ),
                                ),
                              )
                          : null,
                    );
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _InfoChip extends StatelessWidget {
  final IconData icon;
  final String label;

  const _InfoChip({required this.icon, required this.label});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, color: AppColors.primary, size: 14),
          const SizedBox(width: 4),
          Text(
            label,
            style:
                const TextStyle(color: AppColors.textSecondary, fontSize: 12),
          ),
        ],
      ),
    );
  }
}
