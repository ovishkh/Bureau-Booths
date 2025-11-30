import os
from flask import Flask, render_template, request, redirect, url_for, session
import pandas as pd
from datetime import datetime, timedelta
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from http.client import RemoteDisconnected

# ==============================================================================
# --- 1. APP & DATA INITIALIZATION ---
# ==============================================================================
app = Flask(__name__)
app.secret_key = 'your_very_secret_key'

try:
    df_login = pd.read_csv('login.csv')
    df_clients = pd.read_csv('clients.csv')
except FileNotFoundError:
    print("FATAL ERROR: 'login.csv' or 'clients.csv' not found. Please ensure they are in the project folder.")
    exit()

# ==============================================================================
# --- 2. GOOGLE SHEETS API CONFIGURATION ---
# ==============================================================================
gspread_client = None
worksheet = None
try:
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    creds = ServiceAccountCredentials.from_json_keyfile_name('newcred.json', scope)
    gspread_client = gspread.authorize(creds)
    spreadsheet = gspread_client.open("Simulated_Sensor_Data")
    print("Successfully connected to Google Sheets.")
except Exception as e:
    print(f"WARNING: Could not connect to Google Sheets. Live data will be unavailable. Details: {e}")

# ==============================================================================
# --- 3. HELPER FUNCTIONS ---
# ==============================================================================

def get_data_from_sheet():
    if not worksheet: return None
    try:
        data = worksheet.get_all_records()
        df = pd.DataFrame(data)
        if 'timestamp' in df.columns:
            df['timestamp'] = pd.to_datetime(df['timestamp'], format='%m/%d/%Y %H:%M', errors='coerce')
        return df.sort_values(by='timestamp', ascending=True).reset_index(drop=True)
    except Exception as e:
        print(f"Error fetching data from Google Sheet: {e}")
        return None

def load_sensor_data(loc_name, booth_name):
    """
    Always fetch data from Google Sheets—one worksheet per booth.
    """
    required_cols = [
        'timestamp', 'temp_c', 'humidity_pct', 'co2_ppm', 'pir_state',
        'voc', 'pm25_ugm3', 'ch2o_ppm', 'occupancy_count', 'light_lux', 'sound_dBA'
    ]
    numeric_cols = [
        'temp_c', 'humidity_pct', 'co2_ppm', 'voc', 'pm25_ugm3', 'ch2o_ppm',
        'occupancy_count', 'light_lux', 'sound_dBA'
    ]

    # Return None immediately if the spreadsheet object isn't available.
    if spreadsheet is None:
        print("ERROR: Google Sheets connection not established. Cannot load sensor data.")
        return None

    # Dynamically construct the worksheet name (e.g., "Adelaide_BoothA")
    worksheet_name = f"{loc_name.replace(' ', '')}_{booth_name.replace(' ', '')}"
    
    try:
        # 2. Fetch the data from the correct worksheet.
        worksheet = spreadsheet.worksheet(worksheet_name)
        data = worksheet.get_all_records()
        df = pd.DataFrame(data) if data else None
        print(f"Successfully loaded data from Google worksheet: {worksheet_name}")

    except gspread.exceptions.WorksheetNotFound:
        print(f"ERROR: Worksheet '{worksheet_name}' not found in the spreadsheet.")
        return None
    except Exception as e:
        print(f"An unexpected error occurred while fetching data from '{worksheet_name}': {e}")
        return None

    # 3. Perform the crucial data cleaning and type conversion.
    if df is not None and not df.empty:
        # Ensure all required columns exist, filling with None if missing
        for col in required_cols:
            if col not in df.columns:
                df[col] = None
        
        # Convert all sensor reading columns to a numeric type
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')
            
        # Ensure the 'time' column is always a datetime object
        if 'timestamp' in df.columns:
            df['timestamp'] = pd.to_datetime(df['timestamp'], errors='coerce')
        
        # Sort by time to ensure the last row is always the latest reading
        return df.sort_values(by='timestamp').reset_index(drop=True)
        
    return None

def calculate_comfort_score(row):
    """
    Calculates a comfort score (0-100) for a single row of sensor data.
    Each metric is scored from 0-100 and the final score is a weighted average.
    """
    scores = {}
    
    # 1. Temperature (Ideal: 20-25°C)
    temp = row.get('temp_c')
    if pd.notna(temp):
        if 20 <= temp <= 25:
            scores['temp'] = 100
        elif 18 <= temp < 20 or 25 < temp <= 27:
            scores['temp'] = 50
        else:
            scores['temp'] = 0

    # 2. Humidity (Ideal: 40-50%)
    hum = row.get('humidity_pct')
    if pd.notna(hum):
        if 40 <= hum <= 50:
            scores['hum'] = 100
        elif 30 <= hum < 40 or 50 < hum <= 60:
            scores['hum'] = 50
        else:
            scores['hum'] = 0

    # 3. CO2 (Ideal: < 600 ppm)
    co2 = row.get('co2_ppm')
    if pd.notna(co2):
        if co2 <= 600: scores['co2'] = 100
        elif co2 <= 1000: scores['co2'] = 75
        elif co2 <= 2000: scores['co2'] = 25
        else: scores['co2'] = 0
            
    # 4. VOCs (Ideal: < 300 ppb - assuming your VOC index maps to this)
    voc = row.get('voc')
    if pd.notna(voc):
        if voc <= 300: scores['voc'] = 100
        elif voc <= 500: scores['voc'] = 50
        else: scores['voc'] = 0

    # 5. PM2.5 (Ideal: < 12 µg/m³)
    pm25 = row.get('pm25_ugm3')
    if pd.notna(pm25):
        if pm25 <= 12: scores['pm25'] = 100
        elif pm25 <= 35: scores['pm25'] = 50
        else: scores['pm25'] = 0

    if not scores:
        return 0
    
    # Final score is the average of all available metric scores
    return sum(scores.values()) / len(scores)

def get_locations(df_clients, client_name=None):
    if client_name:
        return df_clients[df_clients['client_name'] == client_name]['location'].unique().tolist()
    else:
        return df_clients['location'].unique().tolist()

# ==============================================================================
# --- 4. FLASK ROUTES ---
# ==============================================================================

@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = str(request.form['password'])
        user_data = df_login[(df_login['username'] == username) & (df_login['password'] == password)]
        if not user_data.empty:
            session['username'] = user_data.iloc[0]['username']
            session['role'] = user_data.iloc[0]['role']
            session['client_name'] = user_data.iloc[0]['client_name']
            return redirect(url_for('dashboard'))
        else:
            return render_template('login.html', error="Invalid credentials")
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard')
def dashboard():
    if 'username' not in session: return redirect(url_for('login'))
    
    client_name = session.get('client_name')
    user_role = session.get('role')
    locations = get_locations(df_clients, client_name if session.get('role') == 'client' else None)
    booths_in_scope = df_clients
    if user_role == 'client':
        booths_in_scope = df_clients[df_clients['client_name'] == client_name]
    
    # Initialize all your data structures
    active_alerts = []
    system_status = []
    utilization_values = []
    currently_occupied_count = 0
    location_summaries = {}
    portfolio_kpis = {}
    avg_comfort_score = 0 
    occupied_booth_details = []

    # Outer loop for each location
    for loc in locations:
        alert_count = 0  # Reset alert count for each new location
        booths_in_loc = df_clients[df_clients['location'] == loc]['booth'].unique().tolist()
        
        # Inner loop for each booth within a location
        for booth_name in booths_in_loc:
            df_booth = load_sensor_data(loc, booth_name)
            
            # --- THIS IS THE CORRECTED LOGIC BLOCK ---
            # Check if data was successfully loaded for the booth
            if df_booth is not None and not df_booth.empty:
                # All logic that depends on 'latest' now happens safely INSIDE this block
                latest = df_booth.iloc[-1]
                co2_val = latest.get('co2_ppm')
                temp_val = latest.get('temp_c')
            comfy_score = latest.get(calculate_comfort_score)
            print(comfy_score)

                #Calculations to see how many are occupied 
            if str(latest.get('pir_state', '')).strip().title() == 'Occupied':
                currently_occupied_count += 1
                occupied_booth_details.append({'location': loc, 'booth': booth})

                # 2. Logic for Active Alerts Log
                if co2_val is not None and co2_val > 1000:
                    active_alerts.append(f"High CO₂ in {loc}, {booth_name}: {int(co2_val)} ppm")
                if temp_val is not None and temp_val > 25:
                    active_alerts.append(f"High Temp in {loc}, {booth_name}: {temp_val}°C")

                # 3. Logic for Booth Status Panel
                last_seen = latest.get('timestamp')
                occ_now = latest.get('occupancy_count')
                occu = latest.get('pir_state')
                system_status.append({'location': loc, 'booth': booth_name, 'last_seen': last_seen, 'occupancy_status': occu, 'count': occ_now, 'comfort_score': comfy_score })
                    
            else:
                # This 'else' block handles the case where no data was found for a booth
                system_status.append({'location': loc, 'booth': booth_name, 'last_seen': 'Never', 'status': 'Offline'})
            # --- END OF CORRECTED LOGIC BLOCK ---
        

        # After checking all booths in a location, assign the total alert count
        location_summaries[loc] = alert_count
        
    # --- NEW DYNAMIC KPI SPOTLIGHT LOGIC ---
    kpi_data = {}
    spotlight_name = None

    # Only generate spotlight data if the user is a client and has locations
    if user_role == 'client' and locations:
        # Pick the first location and first booth for that client to be the spotlight
        spotlight_loc = locations[0]
        spotlight_booth = df_clients[df_clients['location'] == spotlight_loc]['booth'].unique().tolist()[0]
        spotlight_name = f"{spotlight_loc}, {spotlight_booth}"
        
        df_spotlight = load_sensor_data(spotlight_loc, spotlight_booth)

        if df_spotlight is not None and not df_spotlight.empty:
            recent_data = df_spotlight.tail(24)
            # Safely populate kpi_data
            kpi_data = {
                'temp_labels': recent_data['timestamp'].dt.strftime('%H:%M').tolist() if 'timestamp' in recent_data.columns else [],
                'temp_values': recent_data['temp_c'].tolist() if 'temp_c' in recent_data.columns else [],
                'humidity_values': recent_data['humidity_pct'].tolist() if 'humidity_pct' in recent_data.columns else [],
                'occupancy_counts': recent_data['pir_state'].value_counts().to_dict() if 'pir_state' in recent_data.columns else {}}

    # --- NEW: Admin-only Booth Performance Heatmap Logic ---
    booth_performance_data = []
    if user_role ==  "admin" or user_role == "client":
        # Get the date range from the URL, or default to the last 30 days
        end_date_default = datetime.now()
        start_date_default = end_date_default - timedelta(days=29)
        
        start_date_str = request.args.get('start_date')
        end_date_str = request.args.get('end_date')

        start_date = pd.to_datetime(start_date_str) if start_date_str else start_date_default
        end_date = pd.to_datetime(end_date_str) if end_date_str else end_date_default
    

    # Iterate through every booth in your clients.csv
        for index, booth_row in df_clients.iterrows():
            loc_name = booth_row['location']
            booth_name = booth_row['booth']
            max_occ = booth_row['max_occupancy']
            df_booth = load_sensor_data(loc_name, booth_name)
            if df_booth is None or df_booth.empty: continue
            # Apply date filters
            filtered_df = df_booth[(df_booth['timestamp'] >= start_date) & (df_booth['timestamp'] <= (pd.to_datetime(end_date_str) + timedelta(days=1) if end_date_str else end_date))]
            if filtered_df.empty: 
                utilization_values.append(0)
                continue
            # Calculate Temporal Utilization
            temp_util_df = filtered_df.dropna(subset=['pir_state'])
            temporal_utilization = 0
            if not temp_util_df.empty:
                occupied_count = temp_util_df[temp_util_df['pir_state'].astype(str).str.strip() == 'Occupied'].shape[0]
                total_count = temp_util_df.shape[0]
                temporal_utilization = (occupied_count / total_count * 100) if total_count > 0 else 0
            utilization_values.append(temporal_utilization)
            # Calculate Capacity Utilization
            cap_util_df = filtered_df.dropna(subset=['occupancy_count'])
            cap_util_df = cap_util_df[cap_util_df['occupancy_count'] > 0]
            capacity_utilization = 0
            if not cap_util_df.empty and max_occ > 0:
                avg_occupancy = cap_util_df['occupancy_count'].mean()
                capacity_utilization = (avg_occupancy / max_occ * 100)    
            booth_performance_data.append({
                'location': loc_name,
                'booth': booth_name,
                'booth_id': booth_row['booth_id'],
                'temporal_util': temporal_utilization,
                'capacity_util': capacity_utilization
            })
    booth_breakdown = booths_in_scope['location'].value_counts().to_dict()
         
    occupied_breakdown = {}
    if occupied_booth_details:
        df_occupied = pd.DataFrame(occupied_booth_details)
        if not df_occupied.empty:
            occupied_breakdown = df_occupied['location'].value_counts().to_dict()         

    # Finalize Portfolio KPIs
    portfolio_kpis = {
        'total_booths': len(booths_in_scope),
        'currently_occupied': currently_occupied_count,
        'average_utilization': sum(utilization_values) / len(utilization_values) if utilization_values else 0,
        'booth_breakdown': booth_breakdown,       # Add this
        'occupied_breakdown': occupied_breakdown  # And this 
        }
    
    comfort_chart_data = {'label': [], 'values': []}
    if user_role == 'admin' or user_role == 'client':
        all_booth_dfs = []
        for index, row in df_clients.iterrows():
            df_b = load_sensor_data(row['location'], row['booth'])
            if df_b is not None and not df_b.empty:
                all_booth_dfs.append(df_b)
        
        if all_booth_dfs:
            df_all = pd.concat(all_booth_dfs)
            comfort_cols = ['temp_c', 'humidity_pct', 'co2_ppm', 'voc', 'pm25_ugm3', 'light_lux', 'sound_dBA']
            for col in comfort_cols:
                if col in df_all.columns:
                    df_all[col] = pd.to_numeric(df_all[col], errors='coerce')
            
            df_all = df_all.set_index('timestamp').sort_index()
            
            # Resample to get hourly average of all sensor readings across the portfolio
            df_hourly = df_all.resample('h').mean(numeric_only=True)
            df_hourly = df_hourly.dropna(how='all')

            if not df_hourly.empty:
                # Calculate the comfort score for each hour
                df_hourly['comfort_score'] = df_hourly.apply(calculate_comfort_score, axis=1)
                
                # Prepare data for the chart, showing the last 3 days (72 hours)
                comfort_data = df_hourly.tail(72)
                comfort_chart_data = {
                'labels': comfort_data.index.strftime('%Y-%m-%d %H:00').tolist(),
                'values': comfort_data['comfort_score'].astype(float).round(1).tolist()
                }
                avg_comfort_score = df_hourly['comfort_score'].mean() 

    return render_template('dashboard.html', 
                    locations=locations, 
                    location_summaries=location_summaries, 
                    active_alerts=active_alerts,
                    system_status=system_status,
                    kpi_data=kpi_data,
                    spotlight_name=spotlight_name,
                    booth_performance_data=booth_performance_data,
                    portfolio_kpis=portfolio_kpis,
                    comfort_chart_data=comfort_chart_data,
                    avg_comfort_score=avg_comfort_score) # Pass the dynamic name to the template

@app.route('/location/<loc_name>')
def location(loc_name):
    if 'username' not in session:
        return redirect(url_for('login'))

    # FIX #1: Get all locations for the sidebar to render correctly
    client_name = session.get('client_name')
    all_locations = get_locations(df_clients, client_name if session.get('role') == 'client' else None)

    # Get booths and date filters
    booths_in_loc = df_clients[df_clients['location'] == loc_name]['booth'].unique().tolist()
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')

    utilization_data = []
    for booth_name in booths_in_loc:
        df_booth = load_sensor_data(loc_name, booth_name)
        if df_booth is None or df_booth.empty:
            continue

        # Apply date filters
        filtered_df = df_booth.copy()
        if start_date_str:
            filtered_df = filtered_df[filtered_df['timestamp'] >= pd.to_datetime(start_date_str)]
        if end_date_str:
            end_date_inclusive = pd.to_datetime(end_date_str) + timedelta(days=1)
            filtered_df = filtered_df[filtered_df['timestamp'] < end_date_inclusive]
        
        filtered_df.dropna(subset=['pir_state'], inplace=True)
        print(f"[{booth_name}]: Found {len(filtered_df)} rows after date filtering.")

        # FIX #2: Clean the pir_state data to remove whitespace and handle any case issues
        if not filtered_df.empty:
            filtered_df['pir_state'] = filtered_df['pir_state'].astype(str).str.strip()

            occupied_count = filtered_df[filtered_df['pir_state'] == 'Occupied'].shape[0]
            total_count = filtered_df.shape[0]
            print(f"[{booth_name}]: Occupied count = {occupied_count}, Total count = {total_count}")

            utilization_pct = (occupied_count / total_count * 100) if total_count > 0 else 0
            
            utilization_data.append({'booth_name': booth_name, 'utilization': utilization_pct})
    
    print(f"--- Final Utilization Data: {utilization_data} ---\n")        

    # Sort data and prepare for Chart.js
    chart_labels, chart_values = [], []
    has_chart_data = False
    if utilization_data:
        utilization_data.sort(key=lambda x: x['utilization'], reverse=True)
        chart_labels = [item['booth_name'] for item in utilization_data]
        chart_values = [item['utilization'] for item in utilization_data]
        has_chart_data = True

    # Render template, now with 'locations' for the sidebar
    return render_template('location.html',
                           loc_name=loc_name,
                           booths=booths_in_loc,
                           locations=all_locations, 
                           chart_labels=chart_labels,
                           chart_values=chart_values,
                           has_chart_data=has_chart_data,
                           start_date=start_date_str,
                           end_date=end_date_str)

@app.route('/booth/<loc_name>/<booth_name>')
def booth(loc_name, booth_name):
    if 'username' not in session: return redirect(url_for('login'))
    
    df_booth_data = load_sensor_data(loc_name, booth_name)
    has_data = df_booth_data is not None and not df_booth_data.empty

    reading = {}
    historical_context = {}

    if has_data:
        reading = df_booth_data.iloc[-1].to_dict()
        
        
        # --- SAFE HISTORICAL CONTEXT CALCULATION ---
        # Filter for data older than 24 hours
        yesterday_data = df_booth_data[df_booth_data['timestamp'] < (datetime.now() - timedelta(days=1))]
        
        # Only calculate changes if there is historical data to compare against
        if not yesterday_data.empty:
            if 'temp_c' in reading and reading['temp_c'] is not None:
                historical_context['temp_change'] = reading['temp_c'] - yesterday_data['temp_c'].mean()
            if 'humidity_pct' in reading and reading['humidity_pct'] is not None:
                historical_context['hum_change'] = reading['humidity_pct'] - yesterday_data['humidity_pct'].mean()

    client_name = session.get('client_name')
    if session['role'] == 'client':
        allowed_booths = df_clients[(df_clients['client_name'] == client_name) & (df_clients['location'] == loc_name)]
        if booth_name not in allowed_booths['booth'].tolist():
            return "Access Denied", 403
            
    df_booth_data = load_sensor_data(loc_name, booth_name)
    has_data = df_booth_data is not None and not df_booth_data.empty
    
    reading = df_booth_data.iloc[-1].to_dict() if has_data else {}
    
    booth_thresholds = {'temp_c': {'low': 18, 'high': 24}, 'humidity_pct': {'low': 40, 'high': 60}, 'co2_ppm': {'low': 0, 'high': 1000}, 'voc': {'low': 0, 'high': 100}, 'light_lux': {'low': 300, 'high': 460}, 'sound_dBA': {'low': 50, 'high': 120}, 'occupancy_count': {'low': 1, 'high': 5}}
    
    locations = get_locations(df_clients, client_name if session.get('role') == 'client' else None)

    #for the comfort charts
    # --- Comfort chart data (last 72 hours, hourly) ---
    comfort_chart_data = {'labels': [], 'values': []}  # NOTE: 'labels' plural

    if df_booth_data is not None and not df_booth_data.empty:
        df_recent = df_booth_data.copy()

        # Pick datetime column: 'timestamp' preferred, fallback to 'time'
        ts_col = 'timestamp' if 'timestamp' in df_recent.columns else ('time' if 'time' in df_recent.columns else None)

        if ts_col is not None:
            # Ensure datetime and drop bad rows
            df_recent[ts_col] = pd.to_datetime(df_recent[ts_col], errors='coerce')
            df_recent = df_recent.dropna(subset=[ts_col]).sort_values(ts_col)

            # Limit to last 72 hours from "now"
            cutoff = datetime.now() - timedelta(days=3)
            df_recent = df_recent[df_recent[ts_col] >= cutoff]

            if not df_recent.empty:
                # Resample hourly numeric means
                df_hourly = (
                    df_recent
                    .set_index(ts_col)
                    .resample('H')
                    .mean(numeric_only=True)
                    .dropna(how='all')
                )

                if not df_hourly.empty:
                    # Calculate comfort score per hour (your function)
                    # Ensure the function sees expected columns; if it needs others,
                    # it will simply produce NaN which we clean below.
                    df_hourly['comfort_score'] = df_hourly.apply(calculate_comfort_score, axis=1)

                    # Take last 72 hours (up to 72 rows)
                    comfort_data = df_hourly.tail(72)

                    # Build JSON-safe lists
                    labels_list = comfort_data.index.strftime('%Y-%m-%d %H:00').tolist()
                    values_list = comfort_data['comfort_score'].astype(float).round(1).tolist()

                    # Replace NaN with None (JSON-safe)
                    values_list = [None if (v != v) else float(v) for v in values_list]  # v!=v is NaN check

                    comfort_chart_data = {
                        'labels': labels_list,
                        'values': values_list
                    }
    print(comfort_chart_data)
    return render_template('booth.html', reading=reading, historical_context=historical_context , locations=locations, loc_name=loc_name, booth_name=booth_name, thresholds=booth_thresholds, has_data=has_data, comfort_chart_data=comfort_chart_data)

@app.route('/analytics/<loc_name>/<booth_name>/<metric>', methods=['GET', 'POST'])
def analytics(loc_name, booth_name, metric):
    if 'username' not in session: return redirect(url_for('login'))
    
    # --- 1. Security & Data Loading (from your original code) ---
    client_name = session.get('client_name')
    if session['role'] == 'client':
        allowed_booths = df_clients[(df_clients['client_name'] == client_name) & (df_clients['location'] == loc_name)]
        if booth_name not in allowed_booths['booth'].tolist():
            return "Access Denied", 403

    df_booth_data = load_sensor_data(loc_name, booth_name)
    if df_booth_data is None or df_booth_data.empty:
        return render_template('no_data.html', loc_name=loc_name, booth_name=booth_name)

    # --- 2. Centralized Configuration for Metrics (New & Improved) ---
    METRIC_CONFIG = {
        'temp_c': {'name': 'Temperature', 'unit': '°C'},
        'humidity_pct': {'name': 'Humidity', 'unit': '%'},
        'co2_ppm': {'name': 'CO₂ Level', 'unit': 'ppm'},
        'voc': {'name': 'VOC Index', 'unit': 'ppb'},
        'pm25_ugm3': {'name': 'PM2.5', 'unit': 'µg/m³'},
        'ch2o_ppm': {'name': 'Formaldehyde', 'unit': 'ppm'},
        'light_lux': {'name': 'Light Intensity', 'unit': 'lux'},
        'sound_dBA': {'name': 'Sound Level', 'unit': 'dBA'},
        'occupancy_count': {'name': 'Occupancy Count', 'unit': 'people'}
    }
    
    THRESHOLDS = {
        'temp_c': {"low": "18-20", "optimal": "20-25", "high": "> 25"},
        'humidity_pct': {"low": "30-40", "optimal": "40-50", "high": "> 60"},
        'co2_ppm': {"low": "600-1000", "optimal": "< 600", "high": "> 1000"},
        'voc': {"low": "300-500", "optimal": "< 300", "high": "> 500"},
        'pm25_ugm3': {"low": "12-35", "optimal": "< 12", "high": "> 35"}
    }
    
    # --- 3. Metric Validation & Configuration Lookup (Combined Logic) ---
    if metric not in METRIC_CONFIG:
        return "Invalid metric provided", 400

    config = METRIC_CONFIG[metric]
    threshold_data = THRESHOLDS.get(metric, {}) # Get thresholds for the specific metric

    # --- 4. Date Filtering (from your original code, using 'timestamp') ---
    filtered_df = df_booth_data.copy()
    end_date = datetime.now()
    start_date = end_date - timedelta(days=29)
    if request.method == 'POST':
        start_date = pd.to_datetime(request.form.get('start_date'))
        end_date = pd.to_datetime(request.form.get('end_date'))
    
    # Ensure correct column name 'timestamp' is used
    filtered_df = df_booth_data[(df_booth_data['timestamp'] >= start_date) & (df_booth_data['timestamp'] <= end_date)]

    # --- 5. Focused Metric Calculation (New & Efficient) ---
    current_value = None
    average_value = None
    chart_data = {'labels': [], 'values': []}

    if not filtered_df.empty and metric in filtered_df.columns:
        # Calculate single values for the specific metric
        current_value = filtered_df.iloc[-1][metric]
        average_value = filtered_df[metric].mean()
        
        # Resample data daily for a cleaner chart, preventing too many data points
        df_resampled = filtered_df.set_index('timestamp').resample('D').mean(numeric_only=True)
        
        # Drop rows where the metric is NaN after resampling
        df_resampled.dropna(subset=[metric], inplace=True)
        
        chart_data = {
            'labels': df_resampled.index.strftime('%Y-%m-%d').tolist(),
            'values': df_resampled[metric].round(2).tolist()
        }
        print(chart_data)

    # --- 6. Render Template (Combines variables from old and new logic) ---
    return render_template('analytics.html', 
                           loc_name=loc_name, 
                           booth_name=booth_name, 
                           metric_key=metric,
                           metric_name=config['name'],
                           metric_unit=config['unit'],
                           current_value=current_value,
                           average_value=average_value,
                           threshold_data=threshold_data,
                           chart_data=chart_data,
                           start_date=start_date.strftime('%Y-%m-%d'),
                           end_date=end_date.strftime('%Y-%m-%d'))

# --- Run the Application ---
if __name__ == '__main__':
    app.run(debug=True)
