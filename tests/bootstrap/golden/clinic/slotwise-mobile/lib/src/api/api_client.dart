import 'dart:convert';

import 'package:http/http.dart' as http;

import '../config.dart';

/// An error status from the backend, with its RFC 9457 problem document when it sent one.
class ApiException implements Exception {
  ApiException(this.status, [this.problem]);

  final int status;
  final Map<String, dynamic>? problem;

  String get message =>
      (problem?['detail'] ?? problem?['title'] ?? 'HTTP $status').toString();

  @override
  String toString() => 'ApiException($status): $message';
}

/// Calls the backend and decodes its JSON.
class ApiClient {
  ApiClient({http.Client? client, String? baseUrl})
    : _client = client ?? http.Client(),
      baseUrl = baseUrl ?? apiUrl();

  final http.Client _client;
  final String baseUrl;

  static const _accept = {
    'Accept': 'application/json, application/problem+json',
  };
  static const _sendJson = {..._accept, 'Content-Type': 'application/json'};

  /// GET [path] (such as /api/v1/things) and return the decoded JSON body.
  Future<Object?> get(String path) async =>
      _decode(await _client.get(_uri(path), headers: _accept));

  /// POST [body] as JSON to [path] and return the decoded JSON body.
  Future<Object?> post(String path, Object? body) async => _decode(
    await _client.post(_uri(path), headers: _sendJson, body: jsonEncode(body)),
  );

  /// PUT [body] as JSON to [path] (replace the resource) and return the decoded JSON body.
  Future<Object?> put(String path, Object? body) async => _decode(
    await _client.put(_uri(path), headers: _sendJson, body: jsonEncode(body)),
  );

  /// PATCH [body] as JSON to [path] (change some fields) and return the decoded JSON body.
  Future<Object?> patch(String path, Object? body) async => _decode(
    await _client.patch(_uri(path), headers: _sendJson, body: jsonEncode(body)),
  );

  /// DELETE [path] and return the decoded JSON body (usually null: 204 No Content).
  Future<Object?> delete(String path) async =>
      _decode(await _client.delete(_uri(path), headers: _accept));

  /// True when the backend answers its liveness route.
  Future<bool> backendIsUp() async {
    try {
      final body = await get('/healthz');
      return body is Map && body['status'] == 'ok';
    } on Exception {
      return false;
    }
  }

  void close() => _client.close();

  Uri _uri(String path) => Uri.parse('$baseUrl$path');

  Object? _decode(http.Response response) {
    final isJson = (response.headers['content-type'] ?? '').contains('json');
    final body = isJson && response.body.isNotEmpty
        ? jsonDecode(response.body)
        : null;
    if (response.statusCode >= 400) {
      throw ApiException(
        response.statusCode,
        body is Map<String, dynamic> ? body : null,
      );
    }
    return body;
  }
}
