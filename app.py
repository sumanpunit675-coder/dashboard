from flask import Flask, request, jsonify, render_template, send_from_directory
import pandas as pd
import json
import os
import math

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB

ALLOWED_EXTENSIONS = {'csv', 'xlsx', 'xls'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def clean_value(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v

def clean_dict(d):
    return {k: clean_value(v) for k, v in d.items()}

def analyze_dataframe(df):
    result = {}

    # Basic info
    result['rows'] = len(df)
    result['cols'] = len(df.columns)
    result['columns'] = list(df.columns)

    # Missing values
    result['missing_total'] = int(df.isnull().sum().sum())
    result['missing_pct'] = round(result['missing_total'] / (result['rows'] * result['cols']) * 100, 2) if result['rows'] * result['cols'] > 0 else 0

    # Column types
    numeric_cols = df.select_dtypes(include='number').columns.tolist()
    cat_cols = df.select_dtypes(include=['object', 'category']).columns.tolist()
    date_cols = df.select_dtypes(include='datetime').columns.tolist()

    result['numeric_cols'] = numeric_cols
    result['cat_cols'] = cat_cols
    result['date_cols'] = date_cols

    # Sample data (first 100 rows)
    sample = df.head(100).copy()
    sample = sample.where(pd.notnull(sample), None)
    result['sample'] = [clean_dict(row) for row in sample.to_dict(orient='records')]

    # Numeric stats
    stats = {}
    for col in numeric_cols:
        s = df[col].dropna()
        if len(s) == 0:
            continue
        stats[col] = {
            'mean': clean_value(round(float(s.mean()), 4)),
            'median': clean_value(round(float(s.median()), 4)),
            'std': clean_value(round(float(s.std()), 4)),
            'min': clean_value(round(float(s.min()), 4)),
            'max': clean_value(round(float(s.max()), 4)),
            'q25': clean_value(round(float(s.quantile(0.25)), 4)),
            'q75': clean_value(round(float(s.quantile(0.75)), 4)),
            'nulls': int(df[col].isnull().sum()),
        }
    result['stats'] = stats

    # Categorical value counts (top 10)
    cat_counts = {}
    for col in cat_cols[:8]:
        vc = df[col].value_counts().head(10)
        cat_counts[col] = {
            'labels': [str(x) for x in vc.index.tolist()],
            'values': [int(x) for x in vc.values.tolist()]
        }
    result['cat_counts'] = cat_counts

    # Histogram data for first 4 numeric cols
    histograms = {}
    for col in numeric_cols[:4]:
        s = df[col].dropna()
        if len(s) < 2:
            continue
        counts, bin_edges = pd.cut(s, bins=20, retbins=True)
        hist_counts = pd.Series(counts).value_counts(sort=False).tolist()
        labels = [f"{round(float(b.left),2)}" for b in counts.cat.categories]
        histograms[col] = {
            'labels': labels,
            'values': [int(v) for v in hist_counts]
        }
    result['histograms'] = histograms

    # Correlation matrix (top numeric cols)
    if len(numeric_cols) >= 2:
        corr_cols = numeric_cols[:8]
        corr = df[corr_cols].corr().round(3)
        corr = corr.where(pd.notnull(corr), None)
        result['correlation'] = {
            'cols': corr_cols,
            'matrix': [[clean_value(float(v)) if v is not None else None for v in row] for row in corr.values.tolist()]
        }
    else:
        result['correlation'] = None

    return result


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload():
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    if not allowed_file(file.filename):
        return jsonify({'error': 'Only CSV and Excel files are supported'}), 400

    try:
        ext = file.filename.rsplit('.', 1)[1].lower()
        if ext == 'csv':
            df = pd.read_csv(file)
        else:
            df = pd.read_excel(file)

        # Try to parse date columns
        for col in df.select_dtypes(include='object').columns:
            try:
                df[col] = pd.to_datetime(df[col])
            except:
                pass

        analysis = analyze_dataframe(df)
        analysis['filename'] = file.filename
        return jsonify(analysis)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    os.makedirs('uploads', exist_ok=True)
    app.run(debug=True, port=5000)
