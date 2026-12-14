import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:s_connector/main.dart';

void main() {
  testWidgets('SConnectorApp renders navigation tabs', (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues({});
    await tester.pumpWidget(const SConnectorApp());
    await tester.pump();

    expect(find.text('Remote Control'), findsOneWidget);
    expect(find.text('Chat & Voice'), findsOneWidget);
    expect(find.text('Precision Touchpad'), findsOneWidget);
  });
}
