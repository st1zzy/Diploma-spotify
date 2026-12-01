import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import '../../core/i18n/app_strings.dart';
import '../../core/theme/app_theme.dart';
import '../../data/models/music_models.dart';
import '../blocs/player/player_bloc.dart';

class TrackTile extends StatelessWidget {
  final TrackModel track;
  final List<TrackModel>? queue;
  final VoidCallback? onTap;
  final Widget? trailing;

  const TrackTile({
    super.key,
    required this.track,
    this.queue,
    this.onTap,
    this.trailing,
  });

  @override
  Widget build(BuildContext context) {
    return ListTile(
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
      leading: Container(
        width: 50,
        height: 50,
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(6),
          color: AppColors.surface,
          image: track.coverUrl != null
              ? DecorationImage(image: NetworkImage(track.coverUrl!), fit: BoxFit.cover)
              : null,
        ),
        child: track.coverUrl == null
            ? const Icon(Icons.music_note, color: AppColors.textSecondary)
            : null,
      ),
      title: Text(
        track.title,
        style: const TextStyle(color: AppColors.textPrimary, fontWeight: FontWeight.w500),
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
      ),
      subtitle: Text(
        track.artistName ?? context.t.unknownArtist,
        style: const TextStyle(color: AppColors.textSecondary, fontSize: 13),
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
      ),
      trailing: trailing ??
          Text(
            _formatDuration(track.duration.toInt()),
            style: const TextStyle(color: AppColors.textSecondary, fontSize: 13),
          ),
      onTap: onTap ??
          () {
            context.read<PlayerBloc>().add(PlayerPlayRequested(
              track: track,
              queue: queue ?? [track],
            ),);
          },
    );
  }

  String _formatDuration(int seconds) {
    final min = seconds ~/ 60;
    final sec = seconds % 60;
    return '$min:${sec.toString().padLeft(2, '0')}';
  }
}
