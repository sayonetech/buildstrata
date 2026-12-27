import 'dart:convert';

import 'package:app/src/api/api_client.dart';
import 'package:app/src/app.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

ApiClient fakeApi(Future<http.Response> Function() reply) =>
    ApiClient(baseUrl: 'http://api', client: MockClient((_) => reply()));

void main() {
  testWidgets('says the backend is up', (tester) async {
    final api = fakeApi(
      () async => http.Response(
        jsonEncode({'status': 'ok'}),
        200,
        headers: {'content-type': 'application/json'},
      ),
    );
    await tester.pumpWidget(App(api: api));
    expect(find.text('Home'), findsOneWidget);
    expect(find.text('Checking the backend…'), findsOneWidget);
    await tester.pumpAndSettle();
    expect(find.text('The backend is up'), findsOneWidget);
    expect(find.text('http://api'), findsOneWidget);
  });

  testWidgets('says when the backend cannot be reached', (tester) async {
    final api = fakeApi(() async => throw http.ClientException('refused'));
    await tester.pumpWidget(App(api: api));
    await tester.pumpAndSettle();
    expect(find.text('The backend cannot be reached'), findsOneWidget);
  });
}
