import 'dart:convert';

import 'package:app/src/api/api_client.dart';
import 'package:app/src/config.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

http.Response json(
  int status,
  Object? body, {
  String type = 'application/json',
}) => http.Response(jsonEncode(body), status, headers: {'content-type': type});

void main() {
  group('apiUrl', () {
    test('defaults to the backend on this computer', () {
      expect(apiUrl(''), defaultApiUrl);
      expect(apiUrl(), defaultApiUrl);
    });

    test('drops trailing slashes', () {
      expect(apiUrl('http://10.0.2.2:8000/ '), 'http://10.0.2.2:8000');
    });
  });

  group('ApiClient', () {
    test('GET returns the decoded JSON', () async {
      late http.Request sent;
      final api = ApiClient(
        baseUrl: 'http://api',
        client: MockClient((request) async {
          sent = request;
          return json(200, {'id': 1});
        }),
      );
      expect(await api.get('/api/v1/things/1'), {'id': 1});
      expect(sent.url.toString(), 'http://api/api/v1/things/1');
      expect(sent.headers['Accept'], contains('application/problem+json'));
    });

    test('POST sends JSON', () async {
      late http.Request sent;
      final api = ApiClient(
        baseUrl: 'http://api',
        client: MockClient((request) async {
          sent = request;
          return json(201, {'id': 2});
        }),
      );
      expect(await api.post('/api/v1/things', {'name': 'a'}), {'id': 2});
      expect(sent.headers['Content-Type'], startsWith('application/json'));
      expect(jsonDecode(sent.body), {'name': 'a'});
    });

    test('PUT and PATCH send JSON with their method', () async {
      final sent = <http.Request>[];
      final api = ApiClient(
        baseUrl: 'http://api',
        client: MockClient((request) async {
          sent.add(request);
          return json(200, {'id': 3});
        }),
      );
      expect(await api.put('/api/v1/things/3', {'name': 'b'}), {'id': 3});
      expect(await api.patch('/api/v1/things/3', {'name': 'c'}), {'id': 3});
      expect(sent.map((r) => r.method), ['PUT', 'PATCH']);
      for (final request in sent) {
        expect(request.url.toString(), 'http://api/api/v1/things/3');
        expect(request.headers['Content-Type'], startsWith('application/json'));
        expect(request.headers['Accept'], contains('application/problem+json'));
      }
      expect(jsonDecode(sent[0].body), {'name': 'b'});
      expect(jsonDecode(sent[1].body), {'name': 'c'});
    });

    test('DELETE sends no body and returns null on 204', () async {
      late http.Request sent;
      final api = ApiClient(
        baseUrl: 'http://api',
        client: MockClient((request) async {
          sent = request;
          return http.Response('', 204);
        }),
      );
      expect(await api.delete('/api/v1/things/3'), isNull);
      expect(sent.method, 'DELETE');
      expect(sent.url.toString(), 'http://api/api/v1/things/3');
      expect(sent.body, isEmpty);
    });

    test('an error on DELETE throws ApiException', () async {
      final api = ApiClient(
        baseUrl: 'http://api',
        client: MockClient(
          (_) async => json(409, {
            'title': 'Conflict',
            'status': 409,
          }, type: 'application/problem+json'),
        ),
      );
      expect(
        () => api.delete('/api/v1/things/3'),
        throwsA(
          isA<ApiException>().having((e) => e.message, 'message', 'Conflict'),
        ),
      );
    });

    test('an empty body is null', () async {
      final api = ApiClient(
        baseUrl: 'http://api',
        client: MockClient((_) async => http.Response('', 204)),
      );
      expect(await api.get('/api/v1/things'), isNull);
    });

    test('an error status throws ApiException with the problem', () async {
      final problem = {
        'title': 'Not found',
        'status': 404,
        'detail': 'No thing 9',
      };
      final api = ApiClient(
        baseUrl: 'http://api',
        client: MockClient(
          (_) async => json(404, problem, type: 'application/problem+json'),
        ),
      );
      final error = await api
          .get('/api/v1/things/9')
          .then<Object?>((_) => null, onError: (Object e) => e);
      expect(error, isA<ApiException>());
      expect((error! as ApiException).status, 404);
      expect((error as ApiException).problem, problem);
      expect(error.message, 'No thing 9');
      expect(error.toString(), 'ApiException(404): No thing 9');
    });

    test('an error without a body says the status', () async {
      final api = ApiClient(
        baseUrl: 'http://api',
        client: MockClient((_) async => http.Response('', 502)),
      );
      expect(
        () => api.get('/x'),
        throwsA(
          isA<ApiException>().having((e) => e.message, 'message', 'HTTP 502'),
        ),
      );
    });

    test('backendIsUp is true when /healthz says ok', () async {
      final api = ApiClient(
        baseUrl: 'http://api',
        client: MockClient((_) async => json(200, {'status': 'ok'})),
      );
      expect(await api.backendIsUp(), isTrue);
      api.close();
    });

    test('backendIsUp is false when the backend cannot be reached', () async {
      final api = ApiClient(
        baseUrl: 'http://api',
        client: MockClient((_) async => throw http.ClientException('refused')),
      );
      expect(await api.backendIsUp(), isFalse);
    });

    test('defaults to apiUrl() and a real client', () {
      final api = ApiClient();
      expect(api.baseUrl, apiUrl());
      api.close();
    });
  });
}
