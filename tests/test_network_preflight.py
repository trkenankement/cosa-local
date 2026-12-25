import errno
import socket
import unittest
from unittest.mock import patch

from custom_components.cosa_local.network_preflight import check_ports, check_device_http


class PortPreflightTests(unittest.TestCase):
    def test_private_bind_only_and_close(self):
        with patch('custom_components.cosa_local.network_preflight.socket.socket') as factory:
            sock = factory.return_value.__enter__.return_value
            result = check_ports('192.168.10.2')
            self.assertEqual(result, dict.fromkeys(('mqtt', 'dns_udp', 'dns_tcp', 'clock'), 'available'))
            self.assertEqual(
                [call.args for call in sock.bind.call_args_list],
                [(('192.168.10.2', 8883),), (('192.168.10.2', 53),), (('192.168.10.2', 53),), (('192.168.10.2', 80),)],
            )
            self.assertEqual(
                [call.args for call in factory.call_args_list],
                [
                    (socket.AF_INET, socket.SOCK_STREAM),
                    (socket.AF_INET, socket.SOCK_DGRAM),
                    (socket.AF_INET, socket.SOCK_STREAM),
                    (socket.AF_INET, socket.SOCK_STREAM),
                ],
            )
            self.assertEqual(factory.return_value.__exit__.call_count, 4)
            sock.connect.assert_not_called()
            sock.listen.assert_not_called()
            sock.sendto.assert_not_called()
            # Only the MQTT test uses the listener's SO_REUSEADDR (TIME_WAIT is not "in use").
            sock.setsockopt.assert_called_once_with(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    def test_no_socket_for_invalid_or_nonlocal_address(self):
        with patch('custom_components.cosa_local.network_preflight.socket.socket') as factory:
            for address in (
                '8.8.8.8',
                '0.0.0.0',
                '127.0.0.1',
                '::1',
                'example.test',
                '100.64.0.1',
                '169.254.1.1',
                None,
            ):
                with self.subTest(address=address), self.assertRaises(ValueError):
                    check_ports(address)
            factory.assert_not_called()

    def test_bind_failure_is_classified_and_never_leaks_exception(self):
        with patch('custom_components.cosa_local.network_preflight.socket.socket') as factory:
            sock = factory.return_value.__enter__.return_value
            sock.bind.side_effect = [
                OSError(errno.EADDRINUSE, 'private'),
                OSError(errno.EACCES, 'private'),
                OSError(errno.EADDRNOTAVAIL, 'private'),
                OSError(errno.EIO, 'private'),
            ]
            self.assertEqual(
                check_ports('10.0.0.2'),
                {'mqtt': 'in_use', 'dns_udp': 'denied', 'dns_tcp': 'address_unavailable', 'clock': 'error'},
            )
            self.assertEqual(factory.return_value.__exit__.call_count, 4)

    def test_single_tcp_connection_without_application_data(self):
        with patch('custom_components.cosa_local.network_preflight.socket.socket') as factory:
            sock = factory.return_value.__enter__.return_value
            self.assertEqual(check_device_http('192.168.10.3'), 'tcp_open')
            sock.connect.assert_called_once_with(('192.168.10.3', 80))
            sock.settimeout.assert_called_once_with(2.0)
            sock.send.assert_not_called()
            sock.sendall.assert_not_called()
            sock.sendto.assert_not_called()
            factory.return_value.__exit__.assert_called_once()

    def test_device_probe_never_resolves_or_contacts_public_host(self):
        with patch('custom_components.cosa_local.network_preflight.socket.socket') as factory:
            for target in ('example.test', '1.1.1.1', '127.0.0.1', '::1'):
                with self.subTest(target=target), self.assertRaises(ValueError):
                    check_ports('10.0.0.1', target)
            with self.assertRaises(ValueError):
                check_ports('10.0.0.1', '10.0.0.1')
            factory.assert_not_called()

    def test_closed_device_http_is_not_configuration_result(self):
        with patch('custom_components.cosa_local.network_preflight.socket.socket') as factory:
            sock = factory.return_value.__enter__.return_value
            sock.connect.side_effect = OSError(errno.ECONNREFUSED, 'private')
            result = check_ports('10.0.0.1', '10.0.0.2')
            self.assertEqual(result['device_http'], 'refused')
            self.assertEqual(factory.call_count, 5)
            sock.connect.assert_called_once_with(('10.0.0.2', 80))
            sock.sendall.assert_not_called()
