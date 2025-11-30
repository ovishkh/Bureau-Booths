# Bureau Booths - Smart Office Pod Monitoring System

A Flask-based web application for real-time monitoring and analytics of smart office booth environments across multiple locations. Integrates with Google Sheets to collect and analyze IoT sensor data from office pods/booths.

## 🌟 Features

### Multi-Tenant Architecture
- Support for multiple clients with location-specific booth assignments
- Role-based access control (Admin & Client views)
- Secure session-based authentication

### Real-Time Environmental Monitoring
Monitor comprehensive environmental metrics:
- 🌡️ **Temperature** (°C)
- 💧 **Humidity** (%)
- 🌫️ **CO₂ Levels** (ppm)
- 🧪 **VOC** (Volatile Organic Compounds)
- 🔬 **PM2.5** (Particulate Matter)
- ⚗️ **Formaldehyde** (CH2O)
- 💡 **Light Intensity** (lux)
- 🔊 **Sound Levels** (dBA)
- 👥 **Occupancy Status** (PIR sensors + people count)

### Smart Analytics
- **Comfort Index Score**: 0-100 rating based on environmental conditions
- **Utilization Metrics**: Temporal (time-based) and capacity tracking
- **Historical Trends**: 72-hour rolling analytics with hourly aggregation
- **Performance Heatmaps**: Color-coded booth performance indicators
- **Active Alerts**: Real-time notifications for abnormal conditions

### Dashboard Views
- **Portfolio KPIs**: Total booths, occupancy, average utilization, comfort index
- **Location Analytics**: Compare utilization across booths in each location
- **Booth Deep-Dive**: Individual booth metrics and historical trends
- **Auto-Refresh**: Dashboard updates every 60 seconds

## 🚀 Technology Stack

- **Backend**: Flask (Python 3.x)
- **Data Processing**: Pandas
- **Visualization**: Chart.js
- **Data Source**: Google Sheets API (gspread)
- **Authentication**: OAuth2 Service Account
- **Frontend**: HTML5, CSS3, JavaScript

## 📋 Prerequisites

- Python 3.7+
- Google Cloud Platform account
- Google Sheets API credentials (service account JSON)
- Access to a Google Sheet with sensor data

## 🛠️ Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/yourusername/bureau-booths.git
   cd bureau-booths
   ```

2. **Install dependencies**
   ```bash
   pip install flask pandas gspread oauth2client
   ```

3. **Set up Google Sheets API**
   - Create a service account in Google Cloud Console
   - Download the JSON credentials file
   - Rename it to `newcred.json` and place in the project root
   - Share your Google Sheet with the service account email

4. **Configure data files**
   - Ensure `login.csv` exists with user credentials
   - Ensure `clients.csv` exists with client/location/booth mappings

5. **Update Google Sheet name**
   In `app.py`, update the spreadsheet name:
   ```python
   spreadsheet = gspread_client.open("YOUR_SPREADSHEET_NAME")
   ```

## 🎯 Usage

1. **Start the application**
   ```bash
   python app.py
   ```

2. **Access the web interface**
   - Navigate to `http://localhost:5000`
   - Login with credentials from `login.csv`

3. **Default credentials** (update these!)
   - Admin: `admin` / `admin123`
   - ClientA: `clientA_user` / `passwordA`
   - ClientB: `clientB_user` / `passwordB`
   - ClientC: `clientC_user` / `passwordC`

## 📊 Data Structure

### clients.csv
```csv
client_name,location,booth,booth_id,max_occupancy
clientA,Adelaide,Booth A,ADEL-001,4
clientA,Adelaide,Booth B,ADEL-002,2
```

### Google Sheets Format
Each booth has its own worksheet named: `{Location}_{BoothName}` (e.g., "Adelaide_BoothA")

Required columns:
- `timestamp`: Date/time of reading
- `temp_c`: Temperature in Celsius
- `humidity_pct`: Humidity percentage
- `co2_ppm`: CO₂ in parts per million
- `pir_state`: Occupancy status (Occupied/Vacant)
- `voc`: VOC index
- `pm25_ugm3`: PM2.5 in µg/m³
- `ch2o_ppm`: Formaldehyde in ppm
- `occupancy_count`: Number of people
- `light_lux`: Light intensity in lux
- `sound_dBA`: Sound level in decibels

## 🎨 User Roles

### Admin
- Access to all locations and booths
- Portfolio-wide analytics
- Booth performance heatmaps
- Full system status visibility

### Client
- Access restricted to assigned locations
- KPI spotlight for their booths
- Location-specific analytics
- Individual booth monitoring

## 📈 Comfort Index Calculation

The comfort score (0-100) considers:
- **Temperature**: Optimal 20-25°C
- **Humidity**: Optimal 40-50%
- **CO₂**: Optimal <600 ppm
- **VOC**: Optimal <300 ppb
- **PM2.5**: Optimal <12 µg/m³

## 🔒 Security Notes

⚠️ **Important**: This is a development version
- Change the Flask `secret_key` in production
- Use environment variables for sensitive data
- Implement proper password hashing
- Secure your Google API credentials
- Don't commit `newcred.json` to version control

## 📝 Project Structure

```
bureau-booths/
├── app.py                 # Main Flask application
├── clients.csv            # Client and booth configuration
├── login.csv              # User credentials
├── newcred.json          # Google API credentials (DO NOT COMMIT)
├── static/
│   └── style.css         # Styling
├── templates/
│   ├── analytics.html    # Detailed analytics page
│   ├── booth.html        # Individual booth dashboard
│   ├── dashboard.html    # Main dashboard
│   ├── location.html     # Location overview
│   ├── login.html        # Login page
│   └── sidebar.html      # Navigation sidebar
└── README.md
```

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## 📄 License

This project is licensed under the MIT License.

## 👥 Authors

- Development Team - Initial work

## 🙏 Acknowledgments

- Chart.js for visualization capabilities
- Google Sheets API for data integration
- Flask framework for rapid development

## 📧 Support

For issues and questions, please open an issue in the GitHub repository.

---

**Last Updated**: December 2025
