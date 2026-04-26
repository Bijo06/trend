import os
import pandas as pd
from flask import Flask, render_template, request, jsonify
from werkzeug.utils import secure_filename
import traceback
from datetime import datetime

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def parse_trend_data(file_path):
    # Try reading specific sheet, fallback to default
    xls = pd.ExcelFile(file_path)
    sheet_to_read = 'C&B Base' if 'C&B Base' in xls.sheet_names else 0
    df = pd.read_excel(xls, sheet_name=sheet_to_read)
    
    df.columns = [str(c).upper().strip() for c in df.columns]
    
    # Ensure DATE is datetime
    df['DATE'] = pd.to_datetime(df['DATE'], errors='coerce')
    df = df.dropna(subset=['DATE', 'DEPARTMENT'])
    
    if 'SHIFT' not in df.columns:
        df['SHIFT'] = 'Total'
        
    shifts = ['A', 'B'] if set(['A', 'B']).issubset(df['SHIFT'].unique()) else df['SHIFT'].dropna().unique().tolist()
    
    # Updated Department list in exact order
    DEPARTMENTS_ORDER = [
        "REGISTRATION",
        "MODEL PREPARATION",
        "WAX WORK",
        "CAD MLS",
        "CAD MF",
        "CASTING",
        "PPS",
        "CAD CIO",
        "3D-PRINTING (Job Cards)",
        "AI CAD",
        "CAD EMAX",
        "CAM MILLING",
        "LASERING",
        "CAD CUTBACK",
        "FRAME CUTTING & DIPPING",
        "SINTERING",
        "FRAME GRINDING",
        "METAL",
        "OPAQUE",
        "CERAMIC LAYERING",
        "CONTOURING",
        "GLAZING",
        "FINAL CHECKING",
        "TEMPORARY"
    ]
    
    today = pd.Timestamp(datetime.now().date())
    target_dates = [
        today - pd.Timedelta(days=7),
        today - pd.Timedelta(days=14),
        today - pd.Timedelta(days=21)
    ]
    # Keep them in descending order to match expected UI layout (latest date first left-to-right? 
    # Usually we want Date 1 = 18-04, Date 2 = 11-04, Date 3 = 04-04. Let's provide them in that order.
    
    # Filter dataframe
    df = df[df['DATE'].dt.normalize().isin(target_dates)]
    
    results = {}
    for shift in shifts:
        shift_df = df[df['SHIFT'] == shift]
        
        # Group by Dept and Date
        daily = shift_df.groupby(['DEPARTMENT', 'DATE']).agg({'TARGET': 'sum', 'ACHIEVED': 'sum'}).reset_index()
        
        shift_results = []
        for dept, group in daily.groupby('DEPARTMENT'):
            trends = []
            for t_date in target_dates:
                row = group[group['DATE'].dt.normalize() == t_date]
                if not row.empty:
                    trends.append({
                        'date': t_date.strftime('%d-%m-%Y'),
                        'target': float(row.iloc[0]['TARGET']),
                        'achieved': float(row.iloc[0]['ACHIEVED'])
                    })
                else:
                    trends.append({
                        'date': t_date.strftime('%d-%m-%Y'),
                        'target': 0,
                        'achieved': 0
                    })
            
            # Averages
            avg_target = sum(t['target'] for t in trends) / 3
            avg_achieved = sum(t['achieved'] for t in trends) / 3
            
            shift_results.append({
                'department': str(dept),
                'trends': trends,
                'avg_target': avg_target,
                'avg_achieved': avg_achieved
            })
            
        # Filter out departments that are NOT in the DEPARTMENTS_ORDER
        def is_in_order(item):
            dept_name = item['department'].strip().upper()
            return any(order_dept.upper() in dept_name for order_dept in DEPARTMENTS_ORDER)

        shift_results = [item for item in shift_results if is_in_order(item)]

        # Sort the results according to the predefined DEPARTMENTS_ORDER
        def sort_key(item):
            dept_name = item['department'].strip().upper()
            for i, order_dept in enumerate(DEPARTMENTS_ORDER):
                if order_dept.upper() in dept_name:
                    return i
            return len(DEPARTMENTS_ORDER)
            
        shift_results.sort(key=sort_key)
            
        results[shift] = shift_results
        
    return results

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    if file:
        filename = secure_filename(file.filename)
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)
        try:
            data = parse_trend_data(file_path)
            return jsonify({'success': True, 'data': data})
        except Exception as e:
            traceback.print_exc()
            return jsonify({'success': False, 'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5005)
