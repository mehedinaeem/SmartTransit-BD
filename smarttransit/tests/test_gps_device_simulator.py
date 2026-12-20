"""The standalone demo tool must respect the actual hardware packet/auth contract."""
import io
import json
from contextlib import redirect_stdout, redirect_stderr
from itertools import islice
from unittest import TestCase
from unittest.mock import patch, Mock
from urllib.error import HTTPError, URLError
from urllib.request import Request

from apps.vehicles.api.serializers import VehicleLocationPacketSerializer
from scripts import gps_device_simulator as simulator


class GPSDeviceSimulatorTests(TestCase):
    def setUp(self):
        self.environ = {'GPS_API_URL': 'http://localhost:8000/api/v1/vehicles/location/',
                        'GPS_DEVICE_KEY': 'test-key.secret', 'GPS_VEHICLE_ID': 'BUS-DEMO'}
        self.configuration = simulator.Configuration.from_environment(self.environ)

    def test_missing_variables_and_bad_urls_fail_without_exposing_secrets(self):
        for missing in self.environ:
            values = {key: value for key, value in self.environ.items() if key != missing}
            with self.assertRaises(simulator.ConfigurationError):
                simulator.Configuration.from_environment(values)
        for url in ('file:///tmp/key', 'http://localhost:8000/', 'http://user:password@localhost/api/v1/vehicles/location/',
                    'https://localhost/api/v1/vehicles/location/?key=secret', 'http://localhost:bad/api/v1/vehicles/location/'):
            with self.subTest(url=url), self.assertRaises(simulator.ConfigurationError) as caught:
                simulator.Configuration.from_environment({**self.environ, 'GPS_API_URL': url})
            self.assertNotIn('test-key.secret', str(caught.exception))
        with self.assertRaises(simulator.ConfigurationError):
            simulator.Configuration.from_environment({**self.environ, 'GPS_DEVICE_KEY': 'bad\nheader'})

    def test_route_loops_back_without_jumping_and_packets_pass_real_serializer(self):
        cycle_length = len(simulator.ROUTE)*2-2
        points = list(islice(simulator.route_points(), cycle_length+1))
        self.assertEqual(points[0], points[-1])
        self.assertEqual(points[len(simulator.ROUTE)], simulator.RoutePoint(
            simulator.ROUTE[-2].latitude, simulator.ROUTE[-2].longitude,
            simulator.ROUTE[-2].speed, (simulator.ROUTE[-2].heading+180) % 360))
        for point in points:
            packet = simulator.make_packet('BUS-DEMO', point)
            self.assertEqual(set(packet), {'vehicle_id','latitude','longitude','speed','heading','satellites','hdop','gps_fix','timestamp'})
            serializer = VehicleLocationPacketSerializer(data=packet)
            self.assertTrue(serializer.is_valid(), serializer.errors)
            self.assertTrue(packet['timestamp'].endswith('Z'))

    def test_post_uses_device_header_json_and_bounded_timeout(self):
        response = io.BytesIO(b'{"success":true}'); response.code = 201
        opener = Mock(); opener.open.return_value = response
        packet = simulator.make_packet('BUS-DEMO', simulator.ROUTE[0])
        status, body = simulator.post_packet(opener, self.configuration, packet)
        self.assertEqual(status, 201)
        request = opener.open.call_args.args[0]
        self.assertEqual(request.get_method(), 'POST')
        self.assertEqual(request.get_header('X-device-key'), 'test-key.secret')
        self.assertEqual(json.loads(request.data), packet)
        self.assertEqual(opener.open.call_args.kwargs['timeout'], simulator.HTTP_TIMEOUT_SECONDS)

    def test_http_errors_are_printable_bounded_and_redacted(self):
        opener = Mock()
        opener.open.side_effect = HTTPError(self.configuration.api_url, 400, 'Invalid', {},
                                           io.BytesIO(b'test-key.secret\n\x1b[31m'+b'x'*5000))
        status, body = simulator.post_packet(opener, self.configuration, {})
        self.assertEqual(status, 400)
        self.assertNotIn('test-key.secret', body)
        self.assertNotIn('\x1b', body)
        self.assertIn('[REDACTED]', body)
        self.assertTrue(body.endswith('[truncated]'))

    def test_redirect_never_forwards_device_key(self):
        request = Request(self.configuration.api_url, headers={'X-Device-Key': self.configuration.device_key})
        self.assertIsNone(simulator.NoRedirects().redirect_request(request, None, 302, '', {}, 'https://other.example/'))

    def test_monotonic_pacing_and_clean_ctrl_c(self):
        with patch.dict('os.environ', self.environ), patch.object(simulator, 'post_packet', return_value=(201, 'ok')), \
             patch.object(simulator.time, 'monotonic', side_effect=[10, 10.5]), \
             patch.object(simulator.time, 'sleep', side_effect=KeyboardInterrupt) as sleep, redirect_stdout(io.StringIO()) as output:
            self.assertEqual(simulator.main(), 0)
        sleep.assert_called_once_with(2.5)
        self.assertIn('BUS-DEMO', output.getvalue())
        self.assertIn('HTTP 201', output.getvalue())
        self.assertIn('stopped cleanly', output.getvalue())
        self.assertNotIn('test-key.secret', output.getvalue())

    def test_network_failure_continues_without_printing_url_or_key(self):
        with patch.object(simulator, 'post_packet', side_effect=URLError('private connection detail')), \
             patch.object(simulator.time, 'sleep', side_effect=KeyboardInterrupt), redirect_stdout(io.StringIO()) as output:
            with self.assertRaises(KeyboardInterrupt):
                simulator.run(self.configuration)
        self.assertIn('HTTP unavailable', output.getvalue())
        self.assertNotIn('private connection detail', output.getvalue())

    def test_bad_credentials_stop_instead_of_repeatedly_posting(self):
        with patch.object(simulator, 'post_packet', return_value=(401, 'Unauthorized')) as post, redirect_stdout(io.StringIO()):
            self.assertEqual(simulator.run(self.configuration), 1)
        post.assert_called_once()

    def test_missing_configuration_has_a_clean_exit(self):
        with patch.dict('os.environ', {}, clear=True), redirect_stderr(io.StringIO()) as output:
            self.assertEqual(simulator.main(), 2)
        self.assertIn('GPS_API_URL', output.getvalue())
