CREATE DATABASE IF NOT EXISTS traffic_system;
USE traffic_system;

CREATE TABLE IF NOT EXISTS admins (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL
);

CREATE TABLE IF NOT EXISTS system_settings (
    setting_key VARCHAR(64) PRIMARY KEY,
    setting_value JSON NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS alert_states (
    alert_key VARCHAR(100) PRIMARY KEY,
    alert_id INT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_changed DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_alert_state_active (is_active, last_changed)
);

-- Periodic occupancy snapshots; these are not unique vehicle flow totals.
CREATE TABLE IF NOT EXISTS vehicle_counts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    approach VARCHAR(20) NOT NULL,
    vehicle_type VARCHAR(20) NOT NULL,
    count INT NOT NULL,
    recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_vehicle_snapshot_time_approach (recorded_at, approach)
);

-- Unique tracked line-crossing events used for flow reports and replay.
CREATE TABLE IF NOT EXISTS vehicle_passages (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    approach VARCHAR(20) NOT NULL,
    vehicle_type VARCHAR(20) NOT NULL,
    track_id BIGINT NULL,
    crossed_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    INDEX idx_passages_time_approach (crossed_at, approach),
    INDEX idx_passages_type_time (vehicle_type, crossed_at)
);

CREATE TABLE IF NOT EXISTS traffic_density (
    id INT AUTO_INCREMENT PRIMARY KEY,
    approach VARCHAR(20) NOT NULL,
    density_level ENUM('Low','Medium','High') NOT NULL,
    vehicle_count INT NOT NULL,
    recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_density_time_approach (recorded_at, approach)
);

CREATE TABLE IF NOT EXISTS signal_timings (
    id INT AUTO_INCREMENT PRIMARY KEY,
    approach VARCHAR(20) NOT NULL,
    green_duration INT NOT NULL,
    mode ENUM('auto','manual','emergency') NOT NULL,
    recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_signal_time_approach_mode (recorded_at, approach, mode)
);

CREATE TABLE IF NOT EXISTS emergency_detections (
    id INT AUTO_INCREMENT PRIMARY KEY,
    vehicle_type VARCHAR(20) NOT NULL,
    approach VARCHAR(20) NOT NULL,
    confidence FLOAT NOT NULL,
    detected_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_emergency_detected_at (detected_at)
);

CREATE TABLE IF NOT EXISTS emergency_priority_events (
    id INT AUTO_INCREMENT PRIMARY KEY,
    detection_id INT NOT NULL,
    approach VARCHAR(20) NOT NULL,
    start_time DATETIME NOT NULL,
    end_time DATETIME NULL,
    FOREIGN KEY (detection_id) REFERENCES emergency_detections(id)
);

CREATE TABLE IF NOT EXISTS alerts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    alert_type VARCHAR(30) NOT NULL,
    severity VARCHAR(20) NOT NULL,
    approach VARCHAR(20),
    details TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_alert_type_created (alert_type, created_at)
);

CREATE TABLE IF NOT EXISTS system_events (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    source VARCHAR(40) NOT NULL,
    severity VARCHAR(20) NOT NULL,
    approach VARCHAR(20) NULL,
    details TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_system_events_time (created_at),
    INDEX idx_system_events_source_time (source, created_at)
);

CREATE TABLE IF NOT EXISTS traffic_history (
    id INT AUTO_INCREMENT PRIMARY KEY,
    record_date DATE NOT NULL,
    approach VARCHAR(20) NOT NULL,
    total_vehicles INT NOT NULL,
    avg_density VARCHAR(10),
    emergency_events INT DEFAULT 0
);
