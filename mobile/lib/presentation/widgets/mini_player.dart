import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import '../../core/i18n/app_strings.dart';
import '../../core/theme/app_theme.dart';
import '../../core/utils/url_utils.dart';
import '../../data/models/music_models.dart';
import '../blocs/player/player_bloc.dart';
import '../screens/track/track_detail_screen.dart';

class MiniPlayer extends StatelessWidget {
  final bool detachedFromBottomBar;

  const MiniPlayer({super.key, this.detachedFromBottomBar = false});

  const MiniPlayer.detached({super.key}) : detachedFromBottomBar = true;

  const MiniPlayer.attached({super.key}) : detachedFromBottomBar = false;

  @override
  Widget build(BuildContext context) {
    return BlocBuilder<PlayerBloc, PlayerState>(
      builder: (context, state) {
        if (state.currentTrack == null) return const SizedBox.shrink();
        final track = state.currentTrack!;
        final hasNext = state.queue.isNotEmpty &&
            state.currentIndex < state.queue.length - 1;
        final nextTrack = hasNext ? state.queue[state.currentIndex + 1] : null;
        final cover = resolveApiUrl(track.coverUrl) ??
            resolveApiUrl(track.artist?.imageUrl);
        final progress = state.duration.inMilliseconds > 0
            ? state.position.inMilliseconds / state.duration.inMilliseconds
            : 0.0;

        return Padding(
          padding: EdgeInsets.fromLTRB(
            detachedFromBottomBar ? 10 : 0,
            detachedFromBottomBar ? 6 : 0,
            detachedFromBottomBar ? 10 : 0,
            detachedFromBottomBar ? 8 : 0,
          ),
          child: Container(
            decoration: BoxDecoration(
              borderRadius:
                  BorderRadius.circular(detachedFromBottomBar ? 16 : 0),
              border: Border.all(color: Colors.white10, width: 0.8),
              image: cover != null
                  ? DecorationImage(
                      image: NetworkImage(cover),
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
                  AppColors.primary.withValues(alpha: 0.22),
                  AppColors.background,
                ],
              ),
              boxShadow: detachedFromBottomBar
                  ? const [
                      BoxShadow(
                        color: Colors.black45,
                        blurRadius: 14,
                        offset: Offset(0, 6),
                      ),
                    ]
                  : null,
            ),
            child: ClipRRect(
              borderRadius:
                  BorderRadius.circular(detachedFromBottomBar ? 16 : 0),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  LinearProgressIndicator(
                    value: progress,
                    minHeight: 1.5,
                    backgroundColor: Colors.white10,
                    valueColor: const AlwaysStoppedAnimation(AppColors.primary),
                  ),
                  ListTile(
                    dense: true,
                    contentPadding:
                        const EdgeInsets.symmetric(horizontal: 8, vertical: 0),
                    onTap: () => _openPlayerSheet(context, track.id),
                    leading: Stack(
                      clipBehavior: Clip.none,
                      children: [
                        Container(
                          width: 42,
                          height: 42,
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(8),
                            color: AppColors.surface,
                            image: resolveApiUrl(track.coverUrl) != null
                                ? DecorationImage(
                                    image: NetworkImage(
                                      resolveApiUrl(track.coverUrl)!,
                                    ),
                                    fit: BoxFit.cover,
                                  )
                                : null,
                          ),
                          child: resolveApiUrl(track.coverUrl) == null
                              ? const Icon(
                                  Icons.music_note,
                                  color: AppColors.textSecondary,
                                  size: 22,
                                )
                              : null,
                        ),
                        if (state.isPlaying)
                          Positioned(
                            right: -2,
                            bottom: -2,
                            child: Container(
                              padding: const EdgeInsets.all(2),
                              decoration: BoxDecoration(
                                color: AppColors.primary,
                                shape: BoxShape.circle,
                                border: Border.all(
                                  color: AppColors.cardBackground,
                                  width: 1.2,
                                ),
                              ),
                              child: const Icon(
                                Icons.equalizer_rounded,
                                size: 11,
                                color: Colors.white,
                              ),
                            ),
                          ),
                      ],
                    ),
                    title: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(
                          state.isPlaying
                              ? context.t.nowPlaying
                              : context.t.paused,
                          style: TextStyle(
                            color: state.isPlaying
                                ? AppColors.primary
                                : AppColors.textSecondary,
                            fontSize: 9,
                            fontWeight: FontWeight.w700,
                            letterSpacing: 0.5,
                          ),
                        ),
                        const SizedBox(height: 1),
                        Text(
                          track.title,
                          style: const TextStyle(
                            color: AppColors.textPrimary,
                            fontSize: 14,
                            fontWeight: FontWeight.w600,
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ],
                    ),
                    subtitle: Text(
                      nextTrack != null
                          ? '${track.artistName ?? context.t.unknownArtist} · ${context.t.next}: ${nextTrack.title}'
                          : (track.artistName ?? context.t.unknownArtist),
                      style: const TextStyle(
                        color: AppColors.textSecondary,
                        fontSize: 11.5,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    trailing: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        IconButton(
                          icon: const Icon(
                            Icons.queue_music_rounded,
                            color: AppColors.textSecondary,
                            size: 20,
                          ),
                          onPressed: () => _openQueueSheet(context, state),
                        ),
                        IconButton(
                          icon: const Icon(
                            Icons.skip_previous_rounded,
                            color: AppColors.textPrimary,
                            size: 22,
                          ),
                          onPressed: () => context
                              .read<PlayerBloc>()
                              .add(PlayerPreviousRequested()),
                        ),
                        IconButton(
                          icon: Icon(
                            state.isPlaying
                                ? Icons.pause_rounded
                                : Icons.play_arrow_rounded,
                            color: AppColors.textPrimary,
                            size: 25,
                          ),
                          onPressed: () {
                            if (state.isPlaying) {
                              context
                                  .read<PlayerBloc>()
                                  .add(PlayerPauseRequested());
                            } else {
                              context
                                  .read<PlayerBloc>()
                                  .add(PlayerResumeRequested());
                            }
                          },
                        ),
                        IconButton(
                          icon: const Icon(
                            Icons.skip_next_rounded,
                            color: AppColors.textPrimary,
                            size: 22,
                          ),
                          onPressed: () => context
                              .read<PlayerBloc>()
                              .add(PlayerNextRequested()),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );
  }

  void _openQueueSheet(BuildContext context, PlayerState state) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.cardBackground,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(16)),
      ),
      builder: (ctx) {
        return BlocBuilder<PlayerBloc, PlayerState>(
          builder: (context, queueState) {
            final queue = queueState.queue;
            return SizedBox(
              height: MediaQuery.of(ctx).size.height * 0.72,
              child: Column(
                children: [
                  const SizedBox(height: 10),
                  Container(
                    width: 42,
                    height: 4,
                    decoration: BoxDecoration(
                      color: Colors.white24,
                      borderRadius: BorderRadius.circular(4),
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 10, 12, 6),
                    child: Row(
                      children: [
                        Text(
                          context.t.queue,
                          style: const TextStyle(
                            color: AppColors.textPrimary,
                            fontSize: 18,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                        const Spacer(),
                        IconButton(
                          onPressed: () {
                            context
                                .read<PlayerBloc>()
                                .add(PlayerSmartShuffleRequested());
                            Navigator.pop(ctx);
                          },
                          icon: const Icon(
                            Icons.shuffle_rounded,
                            color: AppColors.primary,
                          ),
                        ),
                      ],
                    ),
                  ),
                  Expanded(
                    child: queue.isEmpty
                        ? Center(
                            child: Text(
                              context.t.queueEmpty,
                              style: const TextStyle(
                                color: AppColors.textSecondary,
                              ),
                            ),
                          )
                        : ReorderableListView.builder(
                            buildDefaultDragHandles: false,
                            itemCount: queue.length,
                            onReorder: (oldIndex, newIndex) {
                              final target =
                                  newIndex > oldIndex ? newIndex - 1 : newIndex;
                              context.read<PlayerBloc>().add(
                                    PlayerQueueMove(
                                      fromIndex: oldIndex,
                                      toIndex: target,
                                    ),
                                  );
                            },
                            itemBuilder: (itemCtx, i) {
                              final t = queue[i];
                              final isCurrent = i == queueState.currentIndex;
                              return Container(
                                key: ValueKey('queue-${t.id}-$i'),
                                margin: const EdgeInsets.symmetric(
                                  horizontal: 10,
                                  vertical: 4,
                                ),
                                decoration: BoxDecoration(
                                  color: isCurrent
                                      ? AppColors.primary
                                          .withValues(alpha: 0.12)
                                      : AppColors.surface
                                          .withValues(alpha: 0.5),
                                  borderRadius: BorderRadius.circular(12),
                                ),
                                child: ListTile(
                                  contentPadding: const EdgeInsets.symmetric(
                                    horizontal: 10,
                                    vertical: 4,
                                  ),
                                  leading: _QueueCover(
                                    track: t,
                                    isCurrent: isCurrent,
                                  ),
                                  title: Text(
                                    t.title,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      color: AppColors.textPrimary,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                  subtitle: Text(
                                    t.artistName ?? context.t.unknownArtist,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      color: AppColors.textSecondary,
                                      fontSize: 12,
                                    ),
                                  ),
                                  trailing: SizedBox(
                                    width: 88,
                                    child: Row(
                                      mainAxisAlignment: MainAxisAlignment.end,
                                      children: [
                                        ReorderableDragStartListener(
                                          index: i,
                                          child: const Icon(
                                            Icons.drag_handle_rounded,
                                            color: AppColors.textSecondary,
                                          ),
                                        ),
                                        IconButton(
                                          icon: const Icon(
                                            Icons.close_rounded,
                                            color: AppColors.textSecondary,
                                          ),
                                          onPressed: () => context
                                              .read<PlayerBloc>()
                                              .add(PlayerQueueRemove(t.id)),
                                        ),
                                      ],
                                    ),
                                  ),
                                  onTap: () {
                                    context.read<PlayerBloc>().add(
                                          PlayerPlayRequested(
                                            track: t,
                                            queue: queue,
                                          ),
                                        );
                                    Navigator.pop(ctx);
                                  },
                                ),
                              );
                            },
                          ),
                  ),
                ],
              ),
            );
          },
        );
      },
    );
  }

  void _openPlayerSheet(BuildContext context, String trackId) {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: Colors.transparent,
      builder: (sheetContext) {
        return FractionallySizedBox(
          heightFactor: 0.95,
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 560),
              child: ClipRRect(
                borderRadius: const BorderRadius.vertical(
                  top: Radius.circular(22),
                ),
                child: TrackDetailScreen(
                  trackId: trackId,
                  asSheet: true,
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}

class _QueueCover extends StatelessWidget {
  final TrackModel track;
  final bool isCurrent;

  const _QueueCover({required this.track, required this.isCurrent});

  @override
  Widget build(BuildContext context) {
    final cover =
        resolveApiUrl(track.coverUrl) ?? resolveApiUrl(track.album?.coverUrl);
    return Stack(
      clipBehavior: Clip.none,
      children: [
        Container(
          width: 44,
          height: 44,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(8),
            color: AppColors.surface,
            image: cover != null
                ? DecorationImage(
                    image: NetworkImage(cover),
                    fit: BoxFit.cover,
                  )
                : null,
          ),
          child: cover == null
              ? const Icon(
                  Icons.music_note_rounded,
                  color: AppColors.textSecondary,
                  size: 20,
                )
              : null,
        ),
        if (isCurrent)
          Positioned(
            right: -2,
            bottom: -2,
            child: Container(
              padding: const EdgeInsets.all(2),
              decoration: BoxDecoration(
                color: AppColors.primary,
                borderRadius: BorderRadius.circular(8),
              ),
              child: const Icon(
                Icons.volume_up_rounded,
                color: Colors.white,
                size: 12,
              ),
            ),
          ),
      ],
    );
  }
}

/// Mini player above system home indicator; avoids overlap with bottom nav on shell screens.
class ScaffoldBottomPlayerBar extends StatelessWidget {
  const ScaffoldBottomPlayerBar({super.key});

  @override
  Widget build(BuildContext context) {
    return const SafeArea(
      top: false,
      minimum: EdgeInsets.only(bottom: 4),
      child: MiniPlayer.detached(),
    );
  }
}
