import '../constants/api_constants.dart';

String? resolveApiUrl(String? rawUrl) {
  if (rawUrl == null || rawUrl.isEmpty) return null;
  if (rawUrl.startsWith('http://') || rawUrl.startsWith('https://')) {
    return rawUrl;
  }
  return '${ApiConstants.baseUrl}$rawUrl';
}
