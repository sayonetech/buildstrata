import 'package:flutter/widgets.dart';

import 'src/api/api_client.dart';
import 'src/app.dart';

void main() {
  runApp(App(api: ApiClient()));
}
