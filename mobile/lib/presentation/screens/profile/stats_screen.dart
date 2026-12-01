import 'package:flutter/material.dart';
import 'package:fl_chart/fl_chart.dart';
import 'package:go_router/go_router.dart';
import '../../../core/i18n/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../data/models/music_models.dart';
import '../../../data/repositories/music_repository.dart';
import '../../../core/di/injection.dart';
import '../../widgets/mini_player.dart';

class StatsScreen extends StatefulWidget {
  const StatsScreen({super.key});

  @override
  State<StatsScreen> createState() => _StatsScreenState();
}

class _StatsScreenState extends State<StatsScreen> {
  UserStatsModel? _stats;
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
      _stats = await getIt<MusicRepository>().getUserStats(days: 30);
      setState(() => _loading = false);
    } catch (e) {
      setState(() { _loading = false; _error = context.t.statsLoadError; });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(context.t.yourMusicStats)),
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
              : RefreshIndicator(
                  color: AppColors.primary,
                  onRefresh: _load,
                  child: ListView(
                    padding: const EdgeInsets.all(16),
                    children: [
                      // Summary cards
                      _buildSummaryCards(),
                      const SizedBox(height: 24),

                      // Top genres
                      if (_stats!.topGenres.isNotEmpty) ...[
                        _buildSectionTitle(context.t.topGenres),
                        const SizedBox(height: 12),
                        _buildGenresChart(),
                        const SizedBox(height: 24),
                      ],

                      // Top artists
                      if (_stats!.topArtists.isNotEmpty) ...[
                        _buildSectionTitle(context.t.topArtists),
                        const SizedBox(height: 12),
                        _buildTopArtists(),
                        const SizedBox(height: 24),
                      ],

                      // Activity chart
                      if (_stats!.activity.isNotEmpty) ...[
                        _buildSectionTitle(context.t.activity30Days),
                        const SizedBox(height: 12),
                        _buildActivityChart(),
                      ],

                      const SizedBox(height: 80),
                    ],
                  ),
                ),
    );
  }

  Widget _buildSummaryCards() {
    return GridView.count(
      crossAxisCount: 2,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      mainAxisSpacing: 12,
      crossAxisSpacing: 12,
      childAspectRatio: 1.35,
      children: [
        _StatCard(
          icon: Icons.headphones_rounded,
          label: context.t.statTime,
          value: _stats!.totalListeningHours >= 1
              ? '${_stats!.totalListeningHours.toStringAsFixed(1)} ${context.t.hoursShort}'
              : '${_stats!.totalListeningMinutes.toStringAsFixed(0)} ${context.t.minutesShort}',
          color: AppColors.primary,
        ),
        _StatCard(
          icon: Icons.play_circle_rounded,
          label: context.t.statListens,
          value: '${_stats!.totalListens}',
          color: Colors.blue,
        ),
        _StatCard(
          icon: Icons.library_music_rounded,
          label: context.t.statUnique,
          value: '${_stats!.uniqueTracks}',
          color: Colors.orange,
        ),
        _StatCard(
          icon: Icons.favorite_rounded,
          label: context.t.statLikes,
          value: '${_stats!.totalLikes}',
          color: Colors.red,
        ),
      ],
    );
  }

  Widget _buildSectionTitle(String title) {
    return Text(
      title,
      style: const TextStyle(
        color: AppColors.textPrimary,
        fontWeight: FontWeight.bold,
        fontSize: 18,
      ),
    );
  }

  Widget _buildGenresChart() {
    final maxCount = _stats!.topGenres.fold<int>(0, (max, g) => g.count > max ? g.count : max);
    final colors = [AppColors.primary, Colors.blue, Colors.orange, Colors.purple, Colors.teal];

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.cardBackground,
        borderRadius: BorderRadius.circular(12),
      ),
      child: SizedBox(
        height: 200,
        child: BarChart(
          BarChartData(
            alignment: BarChartAlignment.spaceAround,
            maxY: maxCount.toDouble() * 1.2,
            barTouchData: BarTouchData(
              touchTooltipData: BarTouchTooltipData(
                getTooltipColor: (_) => AppColors.surface,
                getTooltipItem: (group, groupIndex, rod, rodIndex) {
                  final genre = _stats!.topGenres[group.x.toInt()];
                  return BarTooltipItem(
                    '${genre.genre}\n${genre.count}',
                    const TextStyle(color: AppColors.textPrimary, fontSize: 12),
                  );
                },
              ),
            ),
            titlesData: FlTitlesData(
              show: true,
              bottomTitles: AxisTitles(
                sideTitles: SideTitles(
                  showTitles: true,
                  getTitlesWidget: (value, meta) {
                    final idx = value.toInt();
                    if (idx >= _stats!.topGenres.length) return const SizedBox.shrink();
                    return Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Text(
                        _stats!.topGenres[idx].genre.length > 8
                            ? '${_stats!.topGenres[idx].genre.substring(0, 8)}...'
                            : _stats!.topGenres[idx].genre,
                        style: const TextStyle(color: AppColors.textSecondary, fontSize: 10),
                      ),
                    );
                  },
                ),
              ),
              leftTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
              topTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
              rightTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
            ),
            borderData: FlBorderData(show: false),
            gridData: const FlGridData(show: false),
            barGroups: _stats!.topGenres.asMap().entries.map((e) {
              return BarChartGroupData(
                x: e.key,
                barRods: [
                  BarChartRodData(
                    toY: e.value.count.toDouble(),
                    color: colors[e.key % colors.length],
                    width: 24,
                    borderRadius: const BorderRadius.vertical(top: Radius.circular(6)),
                  ),
                ],
              );
            }).toList(),
          ),
        ),
      ),
    );
  }

  Widget _buildTopArtists() {
    final maxCount = _stats!.topArtists.fold<int>(0, (max, a) => a.count > max ? a.count : max);

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.cardBackground,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        children: _stats!.topArtists.asMap().entries.map((e) {
          final artist = e.value;
          final progress = maxCount > 0 ? artist.count / maxCount : 0.0;

          return Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: GestureDetector(
              onTap: () => context.push('/artist/${artist.id}'),
              child: Row(
                children: [
                  CircleAvatar(
                    radius: 18,
                    backgroundColor: AppColors.surface,
                    backgroundImage: artist.imageUrl != null ? NetworkImage(artist.imageUrl!) : null,
                    child: artist.imageUrl == null
                        ? const Icon(Icons.person, color: AppColors.textSecondary, size: 18)
                        : null,
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          artist.name,
                          style: const TextStyle(color: AppColors.textPrimary, fontWeight: FontWeight.w500, fontSize: 14),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        const SizedBox(height: 4),
                        ClipRRect(
                          borderRadius: BorderRadius.circular(3),
                          child: LinearProgressIndicator(
                            value: progress,
                            minHeight: 6,
                            backgroundColor: Colors.white12,
                            valueColor: const AlwaysStoppedAnimation(AppColors.primary),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 12),
                  Text(
                    '${artist.count}',
                    style: const TextStyle(color: AppColors.textSecondary, fontSize: 13),
                  ),
                ],
              ),
            ),
          );
        }).toList(),
      ),
    );
  }

  Widget _buildActivityChart() {
    if (_stats!.activity.isEmpty) return const SizedBox.shrink();

    final maxCount = _stats!.activity.fold<int>(0, (max, a) => a.count > max ? a.count : max);

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.cardBackground,
        borderRadius: BorderRadius.circular(12),
      ),
      child: SizedBox(
        height: 200,
        child: LineChart(
          LineChartData(
            gridData: FlGridData(
              show: true,
              drawVerticalLine: false,
              horizontalInterval: maxCount > 4 ? (maxCount / 4).ceilToDouble() : 1,
              getDrawingHorizontalLine: (value) => const FlLine(
                color: Colors.white10,
                strokeWidth: 1,
              ),
            ),
            titlesData: FlTitlesData(
              show: true,
              bottomTitles: AxisTitles(
                sideTitles: SideTitles(
                  showTitles: true,
                  interval: (_stats!.activity.length / 5).ceilToDouble().clamp(1, double.infinity),
                  getTitlesWidget: (value, meta) {
                    final idx = value.toInt();
                    if (idx < 0 || idx >= _stats!.activity.length) return const SizedBox.shrink();
                    final date = _stats!.activity[idx].date;
                    if (date == null) return const SizedBox.shrink();
                    final parts = date.split('-');
                    return Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Text(
                        parts.length >= 3 ? '${parts[2]}.${parts[1]}' : date,
                        style: const TextStyle(color: AppColors.textSecondary, fontSize: 9),
                      ),
                    );
                  },
                ),
              ),
              leftTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
              topTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
              rightTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
            ),
            borderData: FlBorderData(show: false),
            minY: 0,
            maxY: maxCount.toDouble() * 1.2,
            lineBarsData: [
              LineChartBarData(
                spots: _stats!.activity.asMap().entries.map((e) {
                  return FlSpot(e.key.toDouble(), e.value.count.toDouble());
                }).toList(),
                isCurved: true,
                color: AppColors.primary,
                barWidth: 2,
                isStrokeCapRound: true,
                dotData: FlDotData(
                  show: _stats!.activity.length <= 14,
                  getDotPainter: (spot, percent, barData, index) =>
                      FlDotCirclePainter(radius: 3, color: AppColors.primary, strokeWidth: 0),
                ),
                belowBarData: BarAreaData(
                  show: true,
                  color: AppColors.primary.withValues(alpha: 0.15),
                ),
              ),
            ],
            lineTouchData: LineTouchData(
              touchTooltipData: LineTouchTooltipData(
                getTooltipColor: (_) => AppColors.surface,
                getTooltipItems: (spots) {
                  return spots.map((spot) {
                    final idx = spot.x.toInt();
                    final date = idx < _stats!.activity.length ? _stats!.activity[idx].date ?? '' : '';
                    return LineTooltipItem(
                      '$date\n${context.t.listensOnDate(spot.y.toInt())}',
                      const TextStyle(color: AppColors.textPrimary, fontSize: 11),
                    );
                  }).toList();
                },
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _StatCard extends StatelessWidget {
  final IconData icon;
  final String label;
  final String value;
  final Color color;

  const _StatCard({
    required this.icon,
    required this.label,
    required this.value,
    required this.color,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppColors.cardBackground,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(icon, color: color, size: 24),
          const Spacer(),
          Text(
            value,
            style: const TextStyle(
              color: AppColors.textPrimary,
              fontWeight: FontWeight.bold,
              fontSize: 20,
            ),
          ),
          Text(
            label,
            style: const TextStyle(color: AppColors.textSecondary, fontSize: 12),
          ),
        ],
      ),
    );
  }
}
