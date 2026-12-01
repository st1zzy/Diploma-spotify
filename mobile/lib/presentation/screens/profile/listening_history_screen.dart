import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import '../../../core/i18n/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../data/models/music_models.dart';
import '../../../data/repositories/music_repository.dart';
import '../../../core/di/injection.dart';
import '../../blocs/player/player_bloc.dart';
import '../../widgets/mini_player.dart';

class ListeningHistoryScreen extends StatefulWidget {
  const ListeningHistoryScreen({super.key});

  @override
  State<ListeningHistoryScreen> createState() => _ListeningHistoryScreenState();
}

class _ListeningHistoryScreenState extends State<ListeningHistoryScreen> {
  List<ListeningHistoryModel> _history = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() { _loading = true; _error = null; });
    try {
      _history = await getIt<MusicRepository>().getListeningHistory(limit: 100);
      setState(() => _loading = false);
    } catch (e) {
      setState(() { _loading = false; _error = context.t.historyLoadError; });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(context.t.listeningHistory)),
      bottomNavigationBar: const ScaffoldBottomPlayerBar(),
      body: _loading
          ? const Center(child: CircularProgressIndicator(color: AppColors.primary))
          : _error != null
              ? Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(_error!, style: const TextStyle(color: AppColors.textSecondary)),
                      const SizedBox(height: 12),
                      ElevatedButton(onPressed: _load, child: Text(context.t.retry)),
                    ],
                  ),
                )
              : _history.isEmpty
                  ? Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(Icons.history_rounded, size: 64, color: AppColors.textSecondary),
                          const SizedBox(height: 12),
                          Text(context.t.historyEmpty, style: const TextStyle(color: AppColors.textSecondary, fontSize: 16)),
                        ],
                      ),
                    )
                  : RefreshIndicator(
                      color: AppColors.primary,
                      onRefresh: _load,
                      child: ListView.builder(
                        itemCount: _history.length,
                        itemBuilder: (ctx, i) {
                          final item = _history[i];
                          final track = item.track;
                          final listenedAt = DateTime.tryParse(item.listenedAt);
                          final timeStr = listenedAt != null
                              ? '${listenedAt.day.toString().padLeft(2, '0')}.${listenedAt.month.toString().padLeft(2, '0')}.${listenedAt.year} ${listenedAt.hour.toString().padLeft(2, '0')}:${listenedAt.minute.toString().padLeft(2, '0')}'
                              : '';

                          return ListTile(
                            contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
                            leading: Container(
                              width: 50,
                              height: 50,
                              decoration: BoxDecoration(
                                borderRadius: BorderRadius.circular(6),
                                color: AppColors.surface,
                                image: track?.coverUrl != null
                                    ? DecorationImage(image: NetworkImage(track!.coverUrl!), fit: BoxFit.cover)
                                    : null,
                              ),
                              child: track?.coverUrl == null
                                  ? const Icon(Icons.music_note, color: AppColors.textSecondary, size: 22)
                                  : null,
                            ),
                            title: Text(
                              track?.title ?? context.t.unknown,
                              style: const TextStyle(color: AppColors.textPrimary, fontWeight: FontWeight.w500),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                            subtitle: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  track?.artistName ?? '',
                                  style: const TextStyle(color: AppColors.textSecondary, fontSize: 12),
                                ),
                                Text(
                                  timeStr,
                                  style: TextStyle(color: AppColors.textSecondary.withValues(alpha: 0.6), fontSize: 11),
                                ),
                              ],
                            ),
                            trailing: item.durationListened > 0
                                ? Text(
                                    '${(item.durationListened / 60).floor()}:${(item.durationListened % 60).floor().toString().padLeft(2, '0')}',
                                    style: const TextStyle(color: AppColors.textSecondary, fontSize: 12),
                                  )
                                : null,
                            onTap: () {
                              if (track != null) {
                                context.read<PlayerBloc>().add(PlayerPlayRequested(
                                  track: track,
                                  queue: _history.where((h) => h.track != null).map((h) => h.track!).toList(),
                                ),);
                              }
                            },
                          );
                        },
                      ),
                    ),
    );
  }
}
