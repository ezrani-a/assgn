from flask import Flask, request, jsonify, render_template_string
import openai
import os
import logging
import io
import sqlite3
from datetime import datetime
import base64
import tempfile
from typing import Dict, Any

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Configuration
app.config['OPENAI_API_KEY'] = os.getenv('OPENAI_API_KEY', 'your-openai-api-key-here')

# Initialize OpenAI
openai.api_key = app.config['OPENAI_API_KEY']

class SimpleAssignmentAssistant:
    def __init__(self):
        self.supported_files = {
            'text': ['.txt'],
            'document': ['.docx']
        }
    
    def extract_text_from_txt(self, txt_data: bytes) -> str:
        """Extract text from TXT file"""
        try:
            return txt_data.decode('utf-8').strip()
        except Exception as e:
            logger.error(f"Error extracting text from TXT: {e}")
            return ""
    
    def extract_text_from_docx(self, docx_data: bytes) -> str:
        """Extract text from DOCX file"""
        try:
            from docx import Document
            document = Document(io.BytesIO(docx_data))
            text = ""
            for paragraph in document.paragraphs:
                text += paragraph.text + "\n"
            return text.strip()
        except ImportError:
            return "Please install python-docx: pip install python-docx"
        except Exception as e:
            logger.error(f"Error extracting text from DOCX: {e}")
            return ""
    
    def process_uploaded_file(self, file_data: bytes, file_extension: str) -> Dict[str, Any]:
        """Process uploaded file and extract text content"""
        file_extension = file_extension.lower()
        
        if file_extension in self.supported_files['text']:
            text = self.extract_text_from_txt(file_data)
            file_type = 'text'
        elif file_extension in self.supported_files['document']:
            text = self.extract_text_from_docx(file_data)
            file_type = 'document'
        else:
            text = ""
            file_type = 'unsupported'
        
        return {
            'text': text,
            'file_type': file_type,
            'success': bool(text)
        }
    
    def create_prompt(self, user_input: str, extracted_text: str = "") -> str:
        """Create a prompt for the AI assistant"""
        if extracted_text:
            prompt = f"""
            You are an AI-powered Assignment Assistant for Ethiopian students. Help with academic questions and assignments.
            
            The student has provided this content:
            \"\"\"{extracted_text}\"\"\"
            
            And they are asking: "{user_input}"
            
            Please provide a helpful, educational response in a clear and structured way.
            """
        else:
            prompt = f"""
            You are an AI-powered Assignment Assistant for Ethiopian students. Help with academic questions and assignments.
            
            The student is asking: "{user_input}"
            
            Please provide a helpful, educational response in a clear and structured way.
            """
        
        return prompt
    
    def get_ai_response(self, prompt: str) -> str:
        """Get response from OpenAI API"""
        try:
            response = openai.ChatCompletion.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are a helpful educational assistant for Ethiopian students."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=1500,
                temperature=0.7
            )
            
            return response.choices[0].message.content.strip()
        
        except Exception as e:
            logger.error(f"Error getting AI response: {e}")
            return "I apologize, but I'm having trouble processing your request right now. Please check your OpenAI API key and try again."

# Initialize the assistant
assistant = SimpleAssignmentAssistant()

# Simple HTML Interface
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>Ethiopian Exam Bot</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 40px; }
        .container { max-width: 800px; margin: 0 auto; }
        .input-area { margin-bottom: 20px; }
        textarea { width: 100%; height: 100px; padding: 10px; }
        button { padding: 10px 20px; background: #007bff; color: white; border: none; cursor: pointer; }
        .response { margin-top: 20px; padding: 20px; background: #f8f9fa; border-radius: 5px; }
    </style>
</head>
<body>
    <div class="container">
        <h1>🇪🇹 Ethiopian Exam Bot</h1>
        <p>Get help with your assignments and exam preparation</p>
        
        <div class="input-area">
            <textarea id="questionInput" placeholder="Ask your question here..."></textarea>
            <br>
            <button onclick="getHelp()">Get Help</button>
        </div>
        
        <div id="response" class="response" style="display:none;">
            <h3>AI Response:</h3>
            <div id="responseContent"></div>
        </div>
    </div>

    <script>
        async function getHelp() {
            const question = document.getElementById('questionInput').value;
            const responseDiv = document.getElementById('response');
            const contentDiv = document.getElementById('responseContent');
            
            if (!question) {
                alert('Please enter a question');
                return;
            }
            
            contentDiv.innerHTML = 'Loading...';
            responseDiv.style.display = 'block';
            
            try {
                const response = await fetch('/api/assist', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({ question: question })
                });
                
                const data = await response.json();
                
                if (data.success) {
                    contentDiv.innerHTML = data.response.replace(/\\n/g, '<br>');
                } else {
                    contentDiv.innerHTML = 'Error: ' + data.error;
                }
            } catch (error) {
                contentDiv.innerHTML = 'Network error: ' + error;
            }
        }
    </script>
</body>
</html>
"""

@app.route('/')
def home():
    return render_template_string(HTML_TEMPLATE)

@app.route('/api/assist', methods=['POST'])
def assist():
    try:
        data = request.get_json()
        question = data.get('question', '').strip()

        if not question:
            return jsonify({
                'success': False,
                'error': 'Please provide a question'
            }), 400

        # Get AI response
        prompt = assistant.create_prompt(question)
        ai_response = assistant.get_ai_response(prompt)

        return jsonify({
            'success': True,
            'response': ai_response,
            'question': question
        })

    except Exception as e:
        logger.error(f"Error in assist endpoint: {e}")
        return jsonify({
            'success': False,
            'error': 'An error occurred. Please try again.'
        }), 500

if __name__ == '__main__':
    # Check OpenAI API key
    if not app.config['OPENAI_API_KEY'] or app.config['OPENAI_API_KEY'] == 'your-openai-api-key-here':
        print("❌ Please set your OPENAI_API_KEY in environment variables or .env file")
        print("Get it from: https://platform.openai.com/api-keys")
        exit(1)
    
    print("🚀 Starting Ethiopian Exam Bot...")
    print("📚 Open http://localhost:5000 in your browser")
    app.run(host='0.0.0.0', port=5000, debug=True)