import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:image_picker/image_picker.dart';
import '../../../core/i18n/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/url_utils.dart';
import '../../../core/events/library_refresh_bus.dart';
import '../../../core/utils/auth_guard.dart';
import '../../../data/models/music_models.dart';
import '../../../data/repositories/music_repository.dart';
import '../../../core/di/injection.dart';
import '../../blocs/player/player_bloc.dart';
import '../../widgets/mini_player.dart';
import '../../widgets/track_tile.dart';

class PlaylistScreen extends StatefulWidget {
  final String playlistId;
  const PlaylistScreen({super.key, required this.playlistId});

  @override
  State<PlaylistScreen> createState() => _PlaylistScreenState();
}

class _PlaylistScreenState extends State<PlaylistScreen> {
  PlaylistModel? _playlist;
  List<TrackModel> _tracks = [];
  bool _loading = true;
  final ImagePicker _imagePicker = ImagePicker();
  late final LibraryRefreshBus _refreshBus;

  @override
  void initState() {
    super.initState();
    _refreshBus = getIt<LibraryRefreshBus>();
    _refreshBus.pulse.addListener(_onExternalRefresh);
    _load();
  }

  @override
  void dispose() {
    _refreshBus.pulse.removeListener(_onExternalRefresh);
    super.dispose();
  }

  void _onExternalRefresh() {
    if (!mounted) return;
    _load();
  }

  Future<void> _load() async {
    try {
      final repo = getIt<MusicRepository>();
      final playlist = await repo.getPlaylist(widget.playlistId);
      if (!mounted) return;
      setState(() {
        _playlist = playlist;
        _tracks = playlist.tracks
            .where((pt) => pt.track != null)
            .map((pt) => pt.track!)
            .toList();
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _loading = false);
    }
  }

  Future<void> _pickAndUploadCover() async {
    if (_playlist == null) return;
    final image = await _imagePicker.pickImage(
      source: ImageSource.gallery,
      imageQuality: 88,
    );
    if (image == null) return;
    try {
      final bytes = await image.readAsBytes();
      final updated = await getIt<MusicRepository>()
          .uploadPlaylistCover(_playlist!.id, bytes, image.name);
      if (!mounted) return;
      setState(() => _playlist = updated);
      _refreshBus.notify();
    } catch (_) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(context.t.coverUploadFailed)),
      );
    }
  }

  Future<void> _showAddTracksSheet() async {
    final allowed = await ensureAuthenticated(
      context,
      message: context.t.signInToManagePlaylists,
    );
    if (!allowed) return;

    final repo = getIt<MusicRepository>();
    List<TrackModel> allTracks = [];
    try {
      allTracks = await repo.getTracks(limit: 100);
    } catch (_) {}

    if (!mounted) return;

    final currentIds = Set<String>.from(_tracks.map((t) => t.id));

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.cardBackground,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => _AddTracksSheet(
        allTracks: allTracks,
        alreadyInPlaylist: currentIds,
        onAddTrack: (track) async {
          await repo.addTrackToPlaylist(widget.playlistId, track.id);
          if (!mounted) return;
          setState(() {
            if (!_tracks.any((t) => t.id == track.id)) {
              _tracks = [..._tracks, track];
            }
          });
          _refreshBus.notify();
        },
        onRemoveTrack: (track) async {
          await repo.removeTrackFromPlaylist(widget.playlistId, track.id);
          if (!mounted) return;
          setState(() {
            _tracks = _tracks.where((t) => t.id != track.id).toList();
          });
          _refreshBus.notify();
        },
      ),
    );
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
    if (_playlist == null) {
      return Scaffold(
        appBar: AppBar(),
        body: Center(
          child: Text(
            context.t.playlistNotFound,
            style: const TextStyle(color: AppColors.textSecondary),
          ),
        ),
      );
    }

    return Scaffold(
      bottomNavigationBar: const ScaffoldBottomPlayerBar(),
      body: RefreshIndicator(
        color: AppColors.primary,
        onRefresh: _load,
        child: CustomScrollView(
          slivers: [
            SliverAppBar(
              expandedHeight: 250,
              pinned: true,
              flexibleSpace: FlexibleSpaceBar(
                title: Text(
                  _playlist!.name,
                  style: const TextStyle(fontWeight: FontWeight.bold),
                ),
                background: Container(
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.topCenter,
                      end: Alignment.bottomCenter,
                      colors: [
                        AppColors.primary.withValues(alpha: 0.35),
                        AppColors.background,
                      ],
                    ),
                  ),
                  child: Center(
                    child: GestureDetector(
                      onTap: _pickAndUploadCover,
                      child: Container(
                        width: 160,
                        height: 160,
                        margin: const EdgeInsets.only(top: 50),
                        decoration: BoxDecoration(
                          borderRadius: BorderRadius.circular(16),
                          color: AppColors.surface,
                          image: resolveApiUrl(_playlist!.coverUrl) != null
                              ? DecorationImage(
                                  image: NetworkImage(
                                    resolveApiUrl(_playlist!.coverUrl)!,
                                  ),
                                  fit: BoxFit.cover,
                                )
                              : null,
                        ),
                        child: resolveApiUrl(_playlist!.coverUrl) == null
                            ? const Icon(
                                Icons.playlist_play_rounded,
                                color: AppColors.primary,
                                size: 64,
                              )
                            : null,
                      ),
                    ),
                  ),
                ),
              ),
              actions: [
                IconButton(
                  icon: const Icon(
                    Icons.add_rounded,
                    color: AppColors.textPrimary,
                  ),
                  tooltip: context.t.addTracks,
                  onPressed: _showAddTracksSheet,
                ),
                PopupMenuButton<String>(
                  icon: const Icon(
                    Icons.more_vert_rounded,
                    color: AppColors.textPrimary,
                  ),
                  color: AppColors.cardBackground,
                  onSelected: (val) async {
                    if (val == 'delete') {
                      await getIt<MusicRepository>()
                          .deletePlaylist(widget.playlistId);
                      _refreshBus.notify();
                      if (!context.mounted) return;
                      Navigator.of(context).pop();
                    }
                  },
                  itemBuilder: (_) => [
                    PopupMenuItem(
                      value: 'delete',
                      child: Text(
                        context.t.deletePlaylist,
                        style: const TextStyle(color: AppColors.error),
                      ),
                    ),
                  ],
                ),
              ],
            ),
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (_playlist!.description != null &&
                        _playlist!.description!.isNotEmpty)
                      Text(
                        _playlist!.description!,
                        style: const TextStyle(
                          color: AppColors.textSecondary,
                          fontSize: 14,
                        ),
                      ),
                    const SizedBox(height: 12),
                    Text(
                      context.t.trackCount(_tracks.length),
                      style: const TextStyle(
                        color: AppColors.textSecondary,
                        fontSize: 13,
                      ),
                    ),
                    const SizedBox(height: 12),
                    BlocBuilder<PlayerBloc, PlayerState>(
                      builder: (context, playerState) {
                        final shuffleOn = playerState.isShuffleEnabled;
                        return Wrap(
                          spacing: 10,
                          runSpacing: 8,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                            ElevatedButton.icon(
                              onPressed: _tracks.isNotEmpty
                                  ? () {
                                      context.read<PlayerBloc>().add(
                                            PlayerPlayRequested(
                                              track: _tracks.first,
                                              queue: _tracks,
                                            ),
                                          );
                                    }
                                  : null,
                              icon: const Icon(Icons.play_arrow_rounded),
                              label: Text(context.t.play),
                            ),
                            OutlinedButton.icon(
                              onPressed: _tracks.isEmpty
                                  ? null
                                  : () {
                                      context.read<PlayerBloc>().add(
                                            PlayerShuffleToggled(),
                                          );
                                    },
                              icon: Icon(
                                Icons.shuffle_rounded,
                                color: shuffleOn
                                    ? Colors.white
                                    : AppColors.primary,
                              ),
                              label: Text(
                                context.t.shuffle,
                                style: TextStyle(
                                  color: shuffleOn
                                      ? Colors.white
                                      : AppColors.primary,
                                ),
                              ),
                              style: OutlinedButton.styleFrom(
                                side: const BorderSide(color: AppColors.primary),
                                backgroundColor: shuffleOn
                                    ? AppColors.primary
                                    : Colors.transparent,
                              ),
                            ),
                            TextButton.icon(
                              onPressed: _showAddTracksSheet,
                              icon: const Icon(Icons.add_rounded, size: 18),
                              label: Text(
                                context.t.addTracks,
                                style: const TextStyle(fontSize: 13),
                              ),
                              style: TextButton.styleFrom(
                                foregroundColor: AppColors.primary,
                              ),
                            ),
                          ],
                        );
                      },
                    ),
                  ],
                ),
              ),
            ),
            _tracks.isEmpty
                ? SliverFillRemaining(
                    child: Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(
                            Icons.queue_music_rounded,
                            color: AppColors.textSecondary,
                            size: 56,
                          ),
                          const SizedBox(height: 12),
                          Text(
                            context.t.noTracksInPlaylist,
                            style:
                                const TextStyle(color: AppColors.textSecondary),
                          ),
                          const SizedBox(height: 16),
                          ElevatedButton.icon(
                            onPressed: _showAddTracksSheet,
                            icon: const Icon(Icons.add_rounded),
                            label: Text(context.t.addTracks),
                          ),
                        ],
                      ),
                    ),
                  )
                : SliverList(
                    delegate: SliverChildBuilderDelegate(
                      (ctx, i) => Dismissible(
                        key: Key(_tracks[i].id),
                        direction: DismissDirection.endToStart,
                        background: Container(
                          color: AppColors.error,
                          alignment: Alignment.centerRight,
                          padding: const EdgeInsets.only(right: 20),
                          child: const Icon(
                            Icons.delete_rounded,
                            color: Colors.white,
                          ),
                        ),
                        onDismissed: (_) async {
                          final removed = _tracks[i];
                          final updated = List<TrackModel>.from(_tracks)
                            ..removeAt(i);
                          setState(() => _tracks = updated);
                          await getIt<MusicRepository>()
                              .removeTrackFromPlaylist(
                            widget.playlistId,
                            removed.id,
                          );
                          _refreshBus.notify();
                        },
                        child: TrackTile(track: _tracks[i], queue: _tracks),
                      ),
                      childCount: _tracks.length,
                    ),
                  ),
            const SliverToBoxAdapter(child: SizedBox(height: 100)),
          ],
        ),
      ),
    );
  }
}

// ─── Add Tracks Bottom Sheet ────────────────────────────────────────────────

class _AddTracksSheet extends StatefulWidget {
  final List<TrackModel> allTracks;
  final Set<String> alreadyInPlaylist;
  final Future<void> Function(TrackModel) onAddTrack;
  final Future<void> Function(TrackModel) onRemoveTrack;

  const _AddTracksSheet({
    required this.allTracks,
    required this.alreadyInPlaylist,
    required this.onAddTrack,
    required this.onRemoveTrack,
  });

  @override
  State<_AddTracksSheet> createState() => _AddTracksSheetState();
}

class _AddTracksSheetState extends State<_AddTracksSheet> {
  final TextEditingController _searchCtrl = TextEditingController();
  List<TrackModel> _filtered = [];
  late final Set<String> _addedIds;
  final Set<String> _loading = {};

  @override
  void initState() {
    super.initState();
    _filtered = widget.allTracks;
    _addedIds = Set<String>.from(widget.alreadyInPlaylist);
    _searchCtrl.addListener(_onSearch);
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  void _onSearch() {
    final q = _searchCtrl.text.toLowerCase().trim();
    setState(() {
      _filtered = q.isEmpty
          ? widget.allTracks
          : widget.allTracks
              .where(
                (t) =>
                    t.title.toLowerCase().contains(q) ||
                    (t.artistName ?? '').toLowerCase().contains(q),
              )
              .toList();
    });
  }

  Future<void> _toggle(TrackModel track) async {
    if (_loading.contains(track.id)) return;
    setState(() => _loading.add(track.id));
    try {
      if (_addedIds.contains(track.id)) {
        await widget.onRemoveTrack(track);
        setState(() => _addedIds.remove(track.id));
      } else {
        await widget.onAddTrack(track);
        setState(() => _addedIds.add(track.id));
      }
    } catch (_) {
    } finally {
      if (mounted) setState(() => _loading.remove(track.id));
    }
  }

  @override
  Widget build(BuildContext context) {
    return DraggableScrollableSheet(
      initialChildSize: 0.85,
      minChildSize: 0.5,
      maxChildSize: 0.95,
      expand: false,
      builder: (ctx, scrollController) => Column(
        children: [
          Container(
            width: 40,
            height: 4,
            margin: const EdgeInsets.symmetric(vertical: 12),
            decoration: BoxDecoration(
              color: AppColors.textSecondary.withValues(alpha: 0.4),
              borderRadius: BorderRadius.circular(2),
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 4),
            child: Text(
              context.t.addTracks,
              style: const TextStyle(
                color: AppColors.textPrimary,
                fontSize: 18,
                fontWeight: FontWeight.bold,
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 4),
            child: TextField(
              controller: _searchCtrl,
              autofocus: false,
              style: const TextStyle(color: AppColors.textPrimary),
              decoration: InputDecoration(
                hintText: context.t.searchHint,
                hintStyle: const TextStyle(color: AppColors.textSecondary),
                prefixIcon: const Icon(
                  Icons.search_rounded,
                  color: AppColors.textSecondary,
                ),
                filled: true,
                fillColor: AppColors.surface,
                contentPadding: const EdgeInsets.symmetric(vertical: 10),
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(12),
                  borderSide: BorderSide.none,
                ),
              ),
            ),
          ),
          Expanded(
            child: _filtered.isEmpty
                ? Center(
                    child: Text(
                      context.t.tracksNotFound,
                      style: const TextStyle(color: AppColors.textSecondary),
                    ),
                  )
                : ListView.builder(
                    controller: scrollController,
                    itemCount: _filtered.length,
                    itemBuilder: (ctx, i) {
                      final track = _filtered[i];
                      final isAdded = _addedIds.contains(track.id);
                      final isLoading = _loading.contains(track.id);
                      return ListTile(
                        contentPadding: const EdgeInsets.symmetric(
                          horizontal: 16,
                          vertical: 2,
                        ),
                        leading: ClipRRect(
                          borderRadius: BorderRadius.circular(6),
                          child: resolveApiUrl(track.coverUrl) != null
                              ? Image.network(
                                  resolveApiUrl(track.coverUrl)!,
                                  width: 44,
                                  height: 44,
                                  fit: BoxFit.cover,
                                  errorBuilder: (_, __, ___) => _placeholder(),
                                )
                              : _placeholder(),
                        ),
                        title: Text(
                          track.title,
                          style: const TextStyle(
                            color: AppColors.textPrimary,
                            fontSize: 14,
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        subtitle: Text(
                          track.artistName ?? context.t.unknownArtist,
                          style: const TextStyle(
                            color: AppColors.textSecondary,
                            fontSize: 12,
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        trailing: SizedBox(
                          width: 40,
                          child: isLoading
                              ? const SizedBox(
                                  width: 24,
                                  height: 24,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                    color: AppColors.primary,
                                  ),
                                )
                              : IconButton(
                                  icon: Icon(
                                    isAdded
                                        ? Icons.check_circle_rounded
                                        : Icons.add_circle_outline_rounded,
                                    color: isAdded
                                        ? AppColors.primary
                                        : AppColors.textSecondary,
                                  ),
                                  onPressed: () => _toggle(track),
                                ),
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }

  Widget _placeholder() => Container(
        width: 44,
        height: 44,
        color: AppColors.surface,
        child: const Icon(
          Icons.music_note_rounded,
          color: AppColors.textSecondary,
          size: 20,
        ),
      );
}
