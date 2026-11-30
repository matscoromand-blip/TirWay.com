<?php
/**
 * Plugin Name: TIRWAY SOS Agent Bridge
 * Description: Приватна технічна діагностика кнопки «Допомога поблизу» для адміністратора.
 * Version: 0.1.0
 * Requires at least: 6.4
 * Requires PHP: 7.4
 * Author: TIRWAY
 * License: GPL-2.0-or-later
 */

namespace Tirway\SOSAgentBridge;

defined( 'ABSPATH' ) || exit;

const VERSION = '0.1.0';
const VERIFIED_NEARBY_VERSION = '1.0.0';

add_action( 'rest_api_init', __NAMESPACE__ . '\\register_health_route' );

function register_health_route() {
	register_rest_route(
		'tirway-sos-agent/v1',
		'/health',
		array(
			'methods'             => \WP_REST_Server::READABLE,
			'permission_callback' => static function () {
				return is_user_logged_in() && current_user_can( 'manage_options' );
			},
			'callback'            => __NAMESPACE__ . '\\health',
		)
	);
}

/**
 * Verify that the expected schema is readable without retrieving user rows.
 */
function table_status() {
	global $wpdb;

	$columns = array(
		'presence' => 'enabled, seen, last_send',
		'alerts'   => 'created, amount',
		'delivery' => 'seen, replied, reply_seen',
	);
	$status = array();
	$previous_suppression = $wpdb->suppress_errors( true );

	try {
		foreach ( $columns as $suffix => $fields ) {
			$table = \Tirway\NearbySOS\table( $suffix );
			$query = $wpdb->prepare( "SELECT $fields FROM %i LIMIT 0", $table );
			$status[ $suffix ] = false !== $wpdb->query( $query );
		}
	} finally {
		$wpdb->suppress_errors( $previous_suppression );
	}

	return $status;
}

function health() {
	$nearby_version_key = 'Tirway\\NearbySOS\\VERSION';
	$nearby_version = defined( $nearby_version_key ) ? constant( $nearby_version_key ) : null;
	$callback = 'Tirway\\NearbySOS\\endpoint';
	$authenticated = false !== has_action( 'wp_ajax_twsos_service', $callback );
	$guest = false !== has_action( 'wp_ajax_nopriv_twsos_service', $callback );
	$verified_schema = VERIFIED_NEARBY_VERSION === $nearby_version && function_exists( 'Tirway\\NearbySOS\\table' );

	$cleanup = 'not_checked';
	$tables = null;
	if ( $verified_schema ) {
		$scheduled = wp_next_scheduled( 'twsos_cleanup' );
		$cleanup = 'missing';
		if ( $scheduled ) {
			$cleanup = $scheduled < time() - 10 * MINUTE_IN_SECONDS ? 'overdue' : 'scheduled';
		}
		$tables = table_status();
	}

	$response = new \WP_REST_Response(
		array(
			'bridge_version' => VERSION,
			'sos_version'    => $nearby_version,
			'ajax'           => array(
				'authenticated' => $authenticated,
				'guest'         => $guest,
			),
			'tables'         => $tables,
			'cleanup'        => $cleanup,
		)
	);
	$response->header( 'Cache-Control', 'private, no-store, max-age=0' );
	return $response;
}
