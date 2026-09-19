CREATE DATABASE traffic_system;
USE traffic_system;

CREATE TABLE admins (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL
);

CREATE TABLE vehicle_counts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    approach VARCHAR(20) NOT NULL,
    vehicle_type VARCHAR(20) NOT NULL,
    count INT NOT NULL,
    recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE traffic_density (
    id INT AUTO_INCREMENT PRIMARY KEY,
    approach VARCHAR(20) NOT NULL,
    density_level ENUM('Low','Medium','High') NOT NULL,
    vehicle_count INT NOT NULL,
    recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE signal_timings (
    id INT AUTO_INCREMENT PRIMARY KEY,
    approach VARCHAR(20) NOT NULL,
    green_duration INT NOT NULL,
    mode ENUM('auto','manual','emergency') NOT NULL,
    recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE emergency_detections (
    id INT AUTO_INCREMENT PRIMARY KEY,
    vehicle_type VARCHAR(20) NOT NULL,
    approach VARCHAR(20) NOT NULL,
    confidence FLOAT NOT NULL,
    detected_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE emergency_priority_events (
    id INT AUTO_INCREMENT PRIMARY KEY,
    detection_id INT NOT NULL,
    approach VARCHAR(20) NOT NULL,
    start_time DATETIME NOT NULL,
    end_time DATETIME NULL,
    FOREIGN KEY (detection_id) REFERENCES emergency_detections(id)
);

CREATE TABLE alerts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    alert_type VARCHAR(30) NOT NULL,
    severity VARCHAR(20) NOT NULL,
    approach VARCHAR(20),
    details TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE traffic_history (
    id INT AUTO_INCREMENT PRIMARY KEY,
    record_date DATE NOT NULL,
    approach VARCHAR(20) NOT NULL,
    total_vehicles INT NOT NULL,
    avg_density VARCHAR(10),
    emergency_events INT DEFAULT 0
);