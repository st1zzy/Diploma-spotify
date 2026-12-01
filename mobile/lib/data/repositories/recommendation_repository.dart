import '../api/api_client.dart';
import '../models/music_models.dart';

class RecommendationRepository {
  final ApiClient _apiClient;

  RecommendationRepository(this._apiClient);

  Future<RecommendationModel> getRecommendations({int limit = 20}) async {
    final data = await _apiClient.getRecommendations(limit: limit);
    return RecommendationModel.fromJson(data);
  }

  Future<RecommendationModel> getWaveRecommendations({int limit = 30}) async {
    final data = await _apiClient.getWaveRecommendations(limit: limit);
    return RecommendationModel.fromJson(data);
  }

  Future<RecommendationModel> getSimilarTracks(String trackId, {int limit = 10}) async {
    final data = await _apiClient.getSimilarTracks(trackId, limit: limit);
    return RecommendationModel.fromJson(data);
  }

  Future<RecommendationModel> getMoodRecommendations(String mood, {int limit = 20}) async {
    final data = await _apiClient.getMoodRecommendations(mood, limit: limit);
    return RecommendationModel.fromJson(data);
  }
}
