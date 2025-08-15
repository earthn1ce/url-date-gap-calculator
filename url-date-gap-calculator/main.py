import requests
from bs4 import BeautifulSoup
from datetime import datetime
import pandas as pd
from flask import Flask, render_template, request, jsonify
import re

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

def fetch_date_elements(url):
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')
        date_elements = []
        date_elements = soup.find_all(class_='date', limit=5)
        if not date_elements:
            for class_name in ['time', 'pubtime', 'publish-time', 'date-time', 'datetime']:
                date_elements = soup.find_all(class_=class_name, limit=5)
                if date_elements:
                    break
        if not date_elements:
            date_pattern = re.compile(r'\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4}|\d{4}\.\d{1,2}\.\d{1,2}')
            all_elements = soup.find_all(string=date_pattern)
            date_elements = [elem.parent for elem in all_elements[:5]]
        if not date_elements:
            for tag in ['span', 'div', 'p', 'td']:
                potential_dates = soup.find_all(tag, string=re.compile(r'\d{4}'))
                if potential_dates:
                    date_elements = potential_dates[:5]
                    break
        date_texts = []
        for element in date_elements:
            if element:
                text = element.get_text(strip=True)
                date_matches = re.findall(r'\d{4}[-/\.]\d{1,2}[-/\.]\d{1,2}|\d{1,2}[-/\.]\d{1,2}[-/\.]\d{4}', text)
                if date_matches:
                    date_texts.extend(date_matches)
                elif text:
                    date_texts.append(text)
        seen = set()
        unique_dates = []
        for date in date_texts:
            if date not in seen:
                seen.add(date)
                unique_dates.append(date)
        return unique_dates[:5]
    except Exception as e:
        print(f"Error fetching URL {url}: {e}")
        return []

def parse_dates(date_list):
    date_formats = [
        "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%Y-%m-%d",
        "%m/%d/%Y", "%m-%d-%Y", "%d.%m.%Y", "%Y.%m.%d",
        "%d/%m/%y", "%d-%m-%y", "%y/%m/%d"
    ]
    dates = []
    for date_str in date_list:
        parsed = False
        for fmt in date_formats:
            try:
                date = datetime.strptime(date_str, fmt)
                dates.append(date)
                parsed = True
                break
            except ValueError:
                pass
        if not parsed:
            return None
    return dates

def calculate_date_gaps(dates):
    n = len(dates)
    if n < 2:
        return None, [], 0
    dates.sort()
    gaps = [(dates[j+1] - dates[j]).days for j in range(n-1)]
    sum_gaps = sum(gaps)
    if n == 5:
        result = sum_gaps / 5
        divisor = 5
    else:
        result = sum_gaps / (n-1)
        divisor = n-1
    return result, gaps, divisor

def process_url(url):
    try:
        print(f"Processing URL: {url}")
        date_texts = fetch_date_elements(url)
        print(f"Found date texts: {date_texts}")
        if len(date_texts) >= 2:
            dates = parse_dates(date_texts)
            print(f"Parsed dates: {dates}")
            if dates:
                result, gaps, divisor = calculate_date_gaps(dates)
                if result is not None:
                    print(f"Result: {result}")
                    return {
                        'result': round(result, 2),
                        'num_dates': len(dates),
                        'dates_detected': [date.strftime('%Y-%m-%d') for date in sorted(dates)],
                        'gaps': gaps,
                        'sum_gaps': sum(gaps),
                        'error': None
                    }
        print("Could not calculate - insufficient or unparseable dates")
        return {
            'result': "Error: Could not calculate",
            'num_dates': len(date_texts),
            'dates_detected': date_texts,
            'gaps': [],
            'sum_gaps': 0,
            'error': "Insufficient or unparseable dates"
        }
    except Exception as e:
        print(f"Exception processing {url}: {str(e)}")
        return {
            'result': f"Error: {str(e)}",
            'num_dates': 0,
            'dates_detected': [],
            'gaps': [],
            'sum_gaps': 0,
            'error': str(e)
        }

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/process_urls', methods=['POST'])
def process_urls():
    try:
        urls = []
        if 'file' in request.files:
            file = request.files['file']
            if file.filename != '':
                df = pd.read_excel(file)
                urls = df.iloc[:, 0].dropna().tolist()
        if 'urls_text' in request.form:
            urls_text = request.form['urls_text'].strip()
            if urls_text:
                url_lines = [line.strip() for line in urls_text.replace('\r\n', '\n').split('\n')]
                urls = [url for url in url_lines if url.strip() and url.startswith('http')]
                print(f"Parsed URLs from text: {urls}")
        if not urls:
            return jsonify({'error': 'No URLs provided'})
        results = []
        for i, url in enumerate(urls):
            print(f"Processing {i+1}/{len(urls)}: {url}")
            result = process_url(url)
            results.append(result)
            print(f"Result for {url}: {result}")
        response_data = []
        for url, result_data in zip(urls, results):
            response_data.append({
                'url': url,
                'result': str(result_data['result']),
                'num_dates': result_data['num_dates'],
                'dates_detected': ', '.join(result_data['dates_detected']) if result_data['dates_detected'] else 'None',
                'gaps': ', '.join(map(str, result_data['gaps'])) if result_data['gaps'] else 'None',
                'sum_gaps': result_data['sum_gaps']
            })
        print(f"Final response data: {response_data}")
        return jsonify({
            'success': True,
            'data': response_data
        })
    except Exception as e:
        return jsonify({'error': str(e)})

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5001, debug=False, use_reloader=False)
