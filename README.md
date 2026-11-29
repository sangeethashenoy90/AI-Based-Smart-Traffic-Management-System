# AI-Based Smart Traffic Management and Emergency Vehicle Priority System

## Project Overview

The **AI-Based Smart Traffic Management and Emergency Vehicle Priority System** is an intelligent traffic management solution that uses Artificial Intelligence, Computer Vision and Deep Learning to monitor traffic conditions and prioritize emergency vehicles.

The system detects and classifies vehicles, calculates traffic density, dynamically allocates traffic signal timings and identifies emergency vehicles such as ambulances, fire trucks and police vehicles.

It provides a web-based dashboard to monitor four traffic approaches: North, South, East and West.

## Key Features

- **Vehicle Detection:** Detects vehicles using the YOLO object detection model.
- **Vehicle Classification:** Identifies cars, buses, trucks and motorcycles.
- **Vehicle Counting:** Counts vehicles crossing the designated counting line.
- **Object Tracking:** Tracks detected vehicles and maintains bounding boxes between detection updates.
- **Adaptive Traffic Signal Control:** Dynamically allocates green signal time based on traffic density.
- **Emergency Vehicle Detection:** Identifies ambulances, fire trucks and police vehicles using a trained YOLO model.
- **Emergency Priority:** Provides priority to emergency vehicles by safely changing signal phases.
- **Real-Time Dashboard:** Displays video feeds, detection results, vehicle counts and signal status.
- **Reports and Analytics:** Provides traffic statistics and congestion analysis.

## Technologies Used

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Backend | Flask |
| Frontend | HTML, CSS, JavaScript |
| Database | MySQL |
| Object Detection | YOLO |
| Computer Vision | OpenCV |
| Object Tracking | Existing vehicle tracking module |
| Data Visualization | Chart.js |
| Development Tools | VS Code, Git, GitHub |

## Traffic Signal Timing

The system uses adaptive signal timings based on vehicle density.

| Traffic Density | Green Signal Duration |
|---|---:|
| Low | 15 seconds |
| Medium | 25 seconds |
| High | 40 seconds |

Additional signal timings:
- Yellow clearance: 3 seconds
- All-red clearance: 1 second

Emergency priority overrides normal traffic scheduling until the emergency vehicle clears the approach.

## System Architecture

```text
       Traffic Video Inputs
                |
                v
            OpenCV
                |
                v
        YOLO Vehicle Detection
                |
          +-----+------+
          |            |
          v            v
    Normal Vehicles  Emergency Vehicles
          |            |
          v            v
    Vehicle Tracking  Emergency Priority
          |            |
          v            v
    Traffic Density   Signal Override
    Calculation       |
          |            |
          +-----+------+
                |
                v
       Adaptive Signal Control
                |
                v
        Flask Web Dashboard
                |
                v
           MySQL Database
                |
                v
        Reports and Analytics
```

## Project Requirements

- Python
- MySQL Server
- Visual Studio Code (recommended)
- Git
- Required YOLO model weights
- Traffic video datasets

## Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/sangeethashenoy90/AI-Based-Smart-Traffic-Management-System.git
```

### 2. Navigate to the Project Folder

```bash
cd AI-Based-Smart-Traffic-Management-System
```

### 3. Create a Virtual Environment

```bash
python -m venv venv
```

### 4. Activate the Virtual Environment

Windows:

```bash
venv\Scripts\activate
```

### 5. Install Dependencies

```bash
pip install -r requirements.txt
```

### 6. Configure MySQL

- Install and start MySQL Server.
- Create the required database.
- Execute the SQL schema provided in the `db` folder.
- Configure database credentials in your local `.env` file.

### 7. Add Required Models and Videos

The model weights and traffic videos are not included in this GitHub repository.

Place the required files in their configured project locations:

- General vehicle model: `yolo11n.pt`
- Emergency vehicle model: `models/emergency_model.pt`
- Traffic videos: `data/traffic_videos/`
- Emergency videos: `data/emergency_videos/`

### 8. Run the Application

```bash
python -B run.py
```

Open your browser:

```text
http://127.0.0.1:5000
```

## Project Scope

This project is developed as a software-based prototype for intersection-level traffic management.

It demonstrates vehicle detection, traffic density analysis, adaptive signal control and emergency vehicle prioritization.

It does not include physical traffic signal hardware or city-wide traffic infrastructure integration.

## Future Enhancements

- Integration with real-world traffic signal hardware.
- Multi-intersection traffic coordination.
- Improved vehicle detection accuracy.
- Cloud-based traffic monitoring.
- Advanced traffic prediction using machine learning.

## Author

**Sangeetha Shenoy**

GitHub: https://github.com/sangeethashenoy90

---

*AI-Based Smart Traffic Management and Emergency Vehicle Priority System*
