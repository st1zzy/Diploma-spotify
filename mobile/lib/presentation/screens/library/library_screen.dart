import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../../../core/i18n/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/url_utils.dart';
import '../../../core/events/library_refresh_bus.dart';
import '../../../core/utils/auth_guard.dart';
import '../../../data/models/music_models.dart';
import '../../../data/repositories/music_repository.dart';
import '../../../core/di/injection.dart';

class LibraryScreen extends StatefulWidget {
  const LibraryScreen({super.key});

  @override
  State<LibraryScreen> createState() => _LibraryScreenState();
}

class _LibraryScreenState extends State<LibraryScreen> {
  static const _pinnedPlaylistsKey = 'library_pinned_playlists_v1';
  static const _maxPinnedPlaylists = 3;

  late final LibraryRefreshBus _refreshBus;
  List<PlaylistModel> _playlists = [];
  List<TrackModel> _likedTracks = [];
  List<String> _pinnedPlaylistIds = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _refreshBus = getIt<LibraryRefreshBus>();
    _refreshBus.pulse.addListener(_onExternalRefresh);
    _loadPinnedPlaylists();
    _load(silent: false);
  }

  void _onExternalRefresh() {
    if (!mounted) return;
    _load(silent: true);
  }

  Future<void> _load({bool silent = false}) async {
    if (!silent && mounted) {
      setState(() => _loading = true);
    }
    try {
      final repo = getIt<MusicRepository>();
      final results = await Future.wait([
        repo.getPlaylists(),
        repo.getLikedTracks(),
      ]);
      final playlists = results[0] as List<PlaylistModel>;
      final liked = results[1] as List<TrackModel>;
      final validIds = playlists.map((p) => p.id).toSet();
      final cleanedPinned =
          _pinnedPlaylistIds.where(validIds.contains).toList(growable: false);
      if (cleanedPinned.length != _pinnedPlaylistIds.length) {
        _pinnedPlaylistIds = cleanedPinned;
        await _savePinnedPlaylists();
      }
      if (!mounted) return;
      setState(() {
        _playlists = playlists;
        _likedTracks = liked;
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _loading = false);
    }
  }

  Future<void> _openPlaylist(String playlistId) async {
    await context.push('/playlist/$playlistId');
    if (!mounted) return;
    await _load(silent: true);
  }

  @override
  void dispose() {
    _refreshBus.pulse.removeListener(_onExternalRefresh);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final pinnedPlaylists = _orderedPinnedPlaylists();
    final otherPlaylists = _orderedOtherPlaylists();
    return Scaffold(
      appBar: AppBar(
        title: Text(context.t.yourLibrary),
        actions: [
          IconButton(
            icon: const Icon(
              Icons.push_pin_rounded,
              color: AppColors.textPrimary,
            ),
            tooltip: context.t.longPressToPin,
            onPressed: () => ScaffoldMessenger.of(context).showSnackBar(
              SnackBar(content: Text(context.t.longPressToPin)),
            ),
          ),
          IconButton(
            icon: const Icon(Icons.add_rounded, color: AppColors.textPrimary),
            onPressed: () => _showCreatePlaylistDialog(context),
          ),
        ],
      ),
      body: _loading
          ? const Center(
              child: CircularProgressIndicator(color: AppColors.primary),
            )
          : RefreshIndicator(
              color: AppColors.primary,
              onRefresh: () => _load(silent: true),
              child: ListView(
                padding: const EdgeInsets.fromLTRB(16, 12, 16, 100),
                children: [
                  _SectionTitle(title: context.t.pinned),
                  const SizedBox(height: 8),
                  _LibraryCard.liked(
                    title: context.t.likedSongs,
                    subtitle: context.t.trackCount(_likedTracks.length),
                    coverUrl: _likedTracks.isNotEmpty
                        ? resolveApiUrl(_likedTracks.first.coverUrl)
                        : null,
                    onTap: _openLikedTracks,
                  ),
                  if (pinnedPlaylists.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    _buildGrid(pinnedPlaylists, pinnedSection: true),
                  ],
                  const SizedBox(height: 18),
                  _SectionTitle(title: context.t.playlists),
                  const SizedBox(height: 8),
                  if (_playlists.isEmpty)
                    Center(
                      child: Padding(
                        padding: const EdgeInsets.symmetric(vertical: 32),
                        child: Text(
                          context.t.noPlaylistsYet,
                          style:
                              const TextStyle(color: AppColors.textSecondary),
                        ),
                      ),
                    )
                  else ...[
                    if (otherPlaylists.isNotEmpty)
                      _buildGrid(otherPlaylists, pinnedSection: false),
                  ],
                ],
              ),
            ),
    );
  }

  Widget _buildGrid(List<PlaylistModel> items, {required bool pinnedSection}) {
    return GridView.builder(
      itemCount: items.length,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 2,
        mainAxisSpacing: 10,
        crossAxisSpacing: 10,
        childAspectRatio: 1.03,
      ),
      itemBuilder: (ctx, i) {
        final pl = items[i];
        final isPinned = _pinnedPlaylistIds.contains(pl.id);
        return _LibraryCard.playlist(
          playlist: pl,
          subtitle: context.t.trackCount(pl.trackCount),
          isPinned: isPinned,
          onTap: () => _openPlaylist(pl.id),
          onLongPress: () => _showPlaylistActions(pl),
          pinTooltip:
              isPinned ? context.t.unpinPlaylist : context.t.pinPlaylist,
          onPinTap: () => _togglePin(pl),
          pinnedSection: pinnedSection,
        );
      },
    );
  }

  Future<void> _openLikedTracks() async {
    await context.push('/liked');
    if (!mounted) return;
    _load(silent: true);
  }

  List<PlaylistModel> _orderedPinnedPlaylists() {
    final byId = {for (final p in _playlists) p.id: p};
    return _pinnedPlaylistIds
        .map((id) => byId[id])
        .whereType<PlaylistModel>()
        .toList(growable: false);
  }

  List<PlaylistModel> _orderedOtherPlaylists() {
    return _playlists
        .where((p) => !_pinnedPlaylistIds.contains(p.id))
        .toList(growable: false);
  }

  Future<void> _loadPinnedPlaylists() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      _pinnedPlaylistIds = prefs.getStringList(_pinnedPlaylistsKey) ?? [];
    } catch (_) {
      _pinnedPlaylistIds = [];
    }
  }

  Future<void> _savePinnedPlaylists() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setStringList(_pinnedPlaylistsKey, _pinnedPlaylistIds);
    } catch (_) {
      // Non-critical cache failure.
    }
  }

  Future<void> _togglePin(PlaylistModel playlist) async {
    final pinned = _pinnedPlaylistIds.contains(playlist.id);
    if (pinned) {
      setState(() {
        _pinnedPlaylistIds = _pinnedPlaylistIds
            .where((id) => id != playlist.id)
            .toList(growable: false);
      });
      await _savePinnedPlaylists();
      return;
    }

    if (_pinnedPlaylistIds.length >= _maxPinnedPlaylists) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(context.t.pinLimitReached(_maxPinnedPlaylists))),
      );
      return;
    }

    setState(() {
      _pinnedPlaylistIds = [..._pinnedPlaylistIds, playlist.id];
    });
    await _savePinnedPlaylists();
  }

  void _showPlaylistActions(PlaylistModel playlist) {
    final isPinned = _pinnedPlaylistIds.contains(playlist.id);
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: AppColors.cardBackground,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(16)),
      ),
      builder: (ctx) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              leading: Icon(
                isPinned ? Icons.push_pin_outlined : Icons.push_pin_rounded,
                color: AppColors.primary,
              ),
              title: Text(
                isPinned ? context.t.unpinPlaylist : context.t.pinPlaylist,
                style: const TextStyle(color: AppColors.textPrimary),
              ),
              onTap: () async {
                Navigator.pop(ctx);
                await _togglePin(playlist);
              },
            ),
            const SizedBox(height: 6),
          ],
        ),
      ),
    );
  }

  Future<void> _showCreatePlaylistDialog(BuildContext context) async {
    final allowed = await ensureAuthenticated(
      context,
      message: context.t.signInToManagePlaylists,
    );
    if (!allowed || !context.mounted) return;
    _presentCreatePlaylistDialog(context);
  }

  void _presentCreatePlaylistDialog(BuildContext context) {
    final controller = TextEditingController();
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppColors.cardBackground,
        title: Text(
          context.t.newPlaylist,
          style: const TextStyle(color: AppColors.textPrimary),
        ),
        content: TextField(
          controller: controller,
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
            onPressed: () => Navigator.pop(ctx),
            child: Text(context.t.cancel),
          ),
          ElevatedButton(
            onPressed: () async {
              if (controller.text.trim().isNotEmpty) {
                await getIt<MusicRepository>()
                    .createPlaylist(controller.text.trim());
                _refreshBus.notify();
                if (!ctx.mounted) return;
                Navigator.pop(ctx);
                _load(silent: true);
              }
            },
            child: Text(context.t.create),
          ),
        ],
      ),
    );
  }
}

class _SectionTitle extends StatelessWidget {
  final String title;
  const _SectionTitle({required this.title});

  @override
  Widget build(BuildContext context) {
    return Text(
      title,
      style: const TextStyle(
        color: AppColors.textPrimary,
        fontSize: 17,
        fontWeight: FontWeight.bold,
      ),
    );
  }
}

class _LibraryCard extends StatelessWidget {
  final String title;
  final String subtitle;
  final String? coverUrl;
  final VoidCallback onTap;
  final VoidCallback? onLongPress;
  final bool isLiked;
  final bool isPinned;
  final String? pinTooltip;
  final VoidCallback? onPinTap;
  final bool pinnedSection;

  const _LibraryCard._({
    required this.title,
    required this.subtitle,
    required this.coverUrl,
    required this.onTap,
    this.onLongPress,
    this.isLiked = false,
    this.isPinned = false,
    this.pinTooltip,
    this.onPinTap,
    this.pinnedSection = false,
  });

  factory _LibraryCard.liked({
    required String title,
    required String subtitle,
    required String? coverUrl,
    required VoidCallback onTap,
  }) {
    return _LibraryCard._(
      title: title,
      subtitle: subtitle,
      coverUrl: coverUrl,
      onTap: onTap,
      isLiked: true,
      isPinned: true,
    );
  }

  factory _LibraryCard.playlist({
    required PlaylistModel playlist,
    required String subtitle,
    required bool isPinned,
    required VoidCallback onTap,
    required VoidCallback onLongPress,
    required String pinTooltip,
    required VoidCallback onPinTap,
    required bool pinnedSection,
  }) {
    return _LibraryCard._(
      title: playlist.name,
      subtitle: subtitle,
      coverUrl: resolveApiUrl(playlist.coverUrl),
      onTap: onTap,
      onLongPress: onLongPress,
      isPinned: isPinned,
      pinTooltip: pinTooltip,
      onPinTap: onPinTap,
      pinnedSection: pinnedSection,
    );
  }

  @override
  Widget build(BuildContext context) {
    final radius = BorderRadius.circular(14);
    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: onTap,
        onLongPress: onLongPress,
        borderRadius: radius,
        child: Ink(
          decoration: BoxDecoration(
            borderRadius: radius,
            color: AppColors.surface.withValues(alpha: 0.8),
            gradient: isLiked
                ? const LinearGradient(
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                    colors: [Color(0xFF4C3EC4), Color(0xFF6B4DFF)],
                  )
                : null,
            image: coverUrl != null
                ? DecorationImage(
                    image: NetworkImage(coverUrl!),
                    fit: BoxFit.cover,
                    colorFilter: ColorFilter.mode(
                      Colors.black.withValues(alpha: isLiked ? 0.32 : 0.45),
                      BlendMode.darken,
                    ),
                  )
                : null,
          ),
          child: Stack(
            children: [
              Positioned.fill(
                child: Container(
                  decoration: BoxDecoration(
                    borderRadius: radius,
                    color: (coverUrl == null && !isLiked)
                        ? AppColors.surface.withValues(alpha: 0.55)
                        : Colors.transparent,
                  ),
                ),
              ),
              Positioned(
                top: 8,
                right: 8,
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    if (pinnedSection && !isLiked)
                      const Icon(
                        Icons.push_pin_rounded,
                        size: 16,
                        color: AppColors.primary,
                      ),
                    if (!isLiked && onPinTap != null) ...[
                      const SizedBox(width: 6),
                      InkWell(
                        borderRadius: BorderRadius.circular(14),
                        onTap: onPinTap,
                        child: Tooltip(
                          message: pinTooltip ?? '',
                          child: Container(
                            padding: const EdgeInsets.all(5),
                            decoration: BoxDecoration(
                              color: Colors.black.withValues(alpha: 0.35),
                              borderRadius: BorderRadius.circular(14),
                            ),
                            child: Icon(
                              isPinned
                                  ? Icons.push_pin_rounded
                                  : Icons.push_pin_outlined,
                              color: Colors.white,
                              size: 14,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisAlignment: MainAxisAlignment.end,
                  children: [
                    if (coverUrl == null && !isLiked)
                      Container(
                        width: 42,
                        height: 42,
                        decoration: BoxDecoration(
                          color: AppColors.cardBackground,
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: const Icon(
                          Icons.playlist_play_rounded,
                          color: AppColors.primary,
                        ),
                      ),
                    if (coverUrl == null && !isLiked)
                      const SizedBox(height: 10),
                    Text(
                      title,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 15,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      subtitle,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        color: Colors.white70,
                        fontSize: 12,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
