from flask import Flask, request, jsonify, render_template_string
import openai
import os
import logging
import io
from PIL import Image
import pytesseract
import pdf2image
from docx import Document
import tempfile
import base64
from typing import Optional, Dict, Any
import json

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Configuration
class Config:
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', 'your-openai-api-key-here')
    SECRET_KEY = os.getenv('SECRET_KEY', 'your-secret-key-here')
    PORT = int(os.getenv('PORT', 5000))
    DEBUG = os.getenv('DEBUG', 'False').lower() == 'true'

app.config.from_object(Config)

# Initialize OpenAI
openai.api_key = app.config['OPENAI_API_KEY']

class AssignmentAssistant:
    def __init__(self):
        # Supported file types
        self.supported_files = {
            'image': ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp'],
            'pdf': ['.pdf'],
            'document': ['.docx', '.doc'],
            'text': ['.txt']
        }
    
    def extract_text_from_image(self, image_data: bytes) -> str:
        """Extract text from image using OCR"""
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix='.png') as temp_file:
                temp_file.write(image_data)
                temp_file_path = temp_file.name
            
            image = Image.open(temp_file_path)
            text = pytesseract.image_to_string(image)
            
            # Clean up
            os.unlink(temp_file_path)
            
            return text.strip()
        except Exception as e:
            logger.error(f"Error extracting text from image: {e}")
            return ""
    
    def extract_text_from_pdf(self, pdf_data: bytes) -> str:
        """Extract text from PDF"""
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as temp_file:
                temp_file.write(pdf_data)
                temp_file_path = temp_file.name
            
            images = pdf2image.convert_from_path(temp_file_path)
            text = ""
            for image in images:
                text += pytesseract.image_to_string(image) + "\n"
            
            # Clean up
            os.unlink(temp_file_path)
            
            return text.strip()
        except Exception as e:
            logger.error(f"Error extracting text from PDF: {e}")
            return ""
    
    def extract_text_from_docx(self, docx_data: bytes) -> str:
        """Extract text from DOCX file"""
        try:
            document = Document(io.BytesIO(docx_data))
            text = ""
            for paragraph in document.paragraphs:
                text += paragraph.text + "\n"
            return text.strip()
        except Exception as e:
            logger.error(f"Error extracting text from DOCX: {e}")
            return ""
    
    def extract_text_from_txt(self, txt_data: bytes) -> str:
        """Extract text from TXT file"""
        try:
            return txt_data.decode('utf-8').strip()
        except Exception as e:
            logger.error(f"Error extracting text from TXT: {e}")
            return ""
    
    def process_uploaded_file(self, file_data: bytes, file_extension: str) -> Dict[str, Any]:
        """Process uploaded file and extract text content"""
        file_extension = file_extension.lower()
        
        if file_extension in self.supported_files['image']:
            text = self.extract_text_from_image(file_data)
            file_type = 'image'
        elif file_extension in self.supported_files['pdf']:
            text = self.extract_text_from_pdf(file_data)
            file_type = 'pdf'
        elif file_extension in self.supported_files['document']:
            text = self.extract_text_from_docx(file_data)
            file_type = 'document'
        elif file_extension in self.supported_files['text']:
            text = self.extract_text_from_txt(file_data)
            file_type = 'text'
        else:
            text = ""
            file_type = 'unsupported'
        
        return {
            'text': text,
            'file_type': file_type,
            'success': bool(text)
        }
    
    def create_assistant_prompt(self, user_input: str, extracted_text: str = "") -> str:
        """Create a well-structured prompt for the AI assistant"""
        base_prompt = """
        You are an AI-powered Assignment Assistant designed to help students with their academic work. 
        Your role is to provide helpful, educational, and accurate assistance with assignments, homework, 
        research, and understanding complex topics.
        
        Guidelines:
        - Provide clear, step-by-step explanations
        - Break down complex concepts into understandable parts
        - Offer examples when helpful
        - Encourage learning and understanding rather than just giving answers
        - Be supportive and patient
        - Format your responses clearly using markdown-style formatting
        
        """
        
        if extracted_text:
            prompt = f"""
            {base_prompt}
            
            The student has provided the following assignment/content:
            \"\"\"{extracted_text}\"\"\"
            
            And they are asking: "{user_input}"
            
            Please provide a helpful, educational response to assist them with their assignment.
            Use proper formatting with headings, bullet points, and clear structure.
            """
        else:
            prompt = f"""
            {base_prompt}
            
            The student is asking: "{user_input}"
            
            Please provide a helpful, educational response to assist them.
            Use proper formatting with headings, bullet points, and clear structure.
            """
        
        return prompt
    
    async def get_ai_response(self, prompt: str) -> str:
        """Get response from OpenAI API"""
        try:
            response = openai.ChatCompletion.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are a helpful AI assistant for students. Provide detailed, educational responses with proper formatting."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=2000,
                temperature=0.7
            )
            
            return response.choices[0].message.content.strip()
        
        except Exception as e:
            logger.error(f"Error getting AI response: {e}")
            return "I apologize, but I'm having trouble processing your request right now. Please try again later."

# Initialize the assistant
assistant = AssignmentAssistant()

# HTML template for the web interface
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI-Powered Assignment Assistant</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        
        .container {
            max-width: 800px;
            margin: 0 auto;
            background: white;
            border-radius: 15px;
            box-shadow: 0 20px 40px rgba(0,0,0,0.1);
            overflow: hidden;
        }
        
        .header {
            background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%);
            color: white;
            padding: 30px;
            text-align: center;
        }
        
        .header h1 {
            font-size: 2.5rem;
            margin-bottom: 10px;
        }
        
        .header p {
            font-size: 1.1rem;
            opacity: 0.9;
        }
        
        .content {
            padding: 30px;
        }
        
        .upload-area {
            border: 2px dashed #d1d5db;
            border-radius: 10px;
            padding: 40px;
            text-align: center;
            margin-bottom: 30px;
            transition: all 0.3s ease;
            cursor: pointer;
        }
        
        .upload-area:hover {
            border-color: #4f46e5;
            background-color: #f8fafc;
        }
        
        .upload-area.dragover {
            border-color: #4f46e5;
            background-color: #e0e7ff;
        }
        
        .upload-icon {
            font-size: 3rem;
            color: #9ca3af;
            margin-bottom: 15px;
        }
        
        .file-input {
            display: none;
        }
        
        .text-input {
            width: 100%;
            min-height: 120px;
            padding: 15px;
            border: 2px solid #d1d5db;
            border-radius: 10px;
            font-size: 1rem;
            resize: vertical;
            margin-bottom: 20px;
            font-family: inherit;
        }
        
        .text-input:focus {
            outline: none;
            border-color: #4f46e5;
        }
        
        .submit-btn {
            background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%);
            color: white;
            border: none;
            padding: 15px 30px;
            font-size: 1.1rem;
            border-radius: 10px;
            cursor: pointer;
            width: 100%;
            transition: all 0.3s ease;
        }
        
        .submit-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 10px 20px rgba(79, 70, 229, 0.3);
        }
        
        .submit-btn:disabled {
            opacity: 0.6;
            cursor: not-allowed;
            transform: none;
        }
        
        .response-area {
            margin-top: 30px;
            padding: 25px;
            background: #f8fafc;
            border-radius: 10px;
            border-left: 4px solid #4f46e5;
        }
        
        .response-title {
            font-weight: 600;
            color: #374151;
            margin-bottom: 15px;
            font-size: 1.2rem;
        }
        
        .response-content {
            line-height: 1.6;
            color: #4b5563;
        }
        
        .file-info {
            background: #dbeafe;
            padding: 15px;
            border-radius: 8px;
            margin-bottom: 20px;
            display: none;
        }
        
        .loading {
            display: none;
            text-align: center;
            padding: 20px;
        }
        
        .spinner {
            border: 4px solid #f3f3f3;
            border-top: 4px solid #4f46e5;
            border-radius: 50%;
            width: 40px;
            height: 40px;
            animation: spin 1s linear infinite;
            margin: 0 auto 15px;
        }
        
        @keyframes spin {
            0% { transform: rotate(0deg); }
            100% { transform: rotate(360deg); }
        }
        
        .supported-formats {
            font-size: 0.9rem;
            color: #6b7280;
            margin-top: 10px;
        }
        
        .error-message {
            background: #fee2e2;
            color: #dc2626;
            padding: 15px;
            border-radius: 8px;
            margin-top: 20px;
            display: none;
        }
        
        .success-message {
            background: #d1fae5;
            color: #065f46;
            padding: 15px;
            border-radius: 8px;
            margin-top: 20px;
            display: none;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🎓 AI Assignment Assistant</h1>
            <p>Get intelligent help with your homework, assignments, and academic questions</p>
        </div>
        
        <div class="content">
            <div class="upload-area" id="uploadArea">
                <div class="upload-icon">📁</div>
                <h3>Upload Your Assignment File</h3>
                <p>Drag & drop your file here or click to browse</p>
                <p class="supported-formats">Supported formats: Images, PDF, Word documents, Text files</p>
                <input type="file" id="fileInput" class="file-input" accept=".jpg,.jpeg,.png,.pdf,.docx,.doc,.txt">
            </div>
            
            <div class="file-info" id="fileInfo">
                <strong>Selected file:</strong> <span id="fileName"></span>
                <br>
                <strong>Extracted text preview:</strong> <span id="textPreview"></span>
            </div>
            
            <textarea 
                id="questionInput" 
                class="text-input" 
                placeholder="Describe your question or what you need help with... (e.g., 'Help me understand this math problem', 'Review my essay', 'Explain this concept')"
            ></textarea>
            
            <button id="submitBtn" class="submit-btn">Get AI Assistance</button>
            
            <div class="loading" id="loading">
                <div class="spinner"></div>
                <p>AI Assistant is analyzing your request...</p>
            </div>
            
            <div class="error-message" id="errorMessage"></div>
            <div class="success-message" id="successMessage"></div>
            
            <div class="response-area" id="responseArea" style="display: none;">
                <div class="response-title">🤖 AI Assistant Response:</div>
                <div class="response-content" id="responseContent"></div>
            </div>
        </div>
    </div>

    <script>
        const uploadArea = document.getElementById('uploadArea');
        const fileInput = document.getElementById('fileInput');
        const fileName = document.getElementById('fileName');
        const textPreview = document.getElementById('textPreview');
        const fileInfo = document.getElementById('fileInfo');
        const questionInput = document.getElementById('questionInput');
        const submitBtn = document.getElementById('submitBtn');
        const loading = document.getElementById('loading');
        const responseArea = document.getElementById('responseArea');
        const responseContent = document.getElementById('responseContent');
        const errorMessage = document.getElementById('errorMessage');
        const successMessage = document.getElementById('successMessage');

        let currentFileData = null;
        let currentFileName = '';

        // Drag and drop functionality
        uploadArea.addEventListener('dragover', (e) => {
            e.preventDefault();
            uploadArea.classList.add('dragover');
        });

        uploadArea.addEventListener('dragleave', () => {
            uploadArea.classList.remove('dragover');
        });

        uploadArea.addEventListener('drop', (e) => {
            e.preventDefault();
            uploadArea.classList.remove('dragover');
            const files = e.dataTransfer.files;
            if (files.length > 0) {
                handleFileSelection(files[0]);
            }
        });

        uploadArea.addEventListener('click', () => {
            fileInput.click();
        });

        fileInput.addEventListener('change', (e) => {
            if (e.target.files.length > 0) {
                handleFileSelection(e.target.files[0]);
            }
        });

        function handleFileSelection(file) {
            currentFileName = file.name;
            fileName.textContent = currentFileName;
            
            const reader = new FileReader();
            reader.onload = function(e) {
                currentFileData = e.target.result.split(',')[1]; // Get base64 data
                textPreview.textContent = 'Processing...';
                fileInfo.style.display = 'block';
                
                // Preview first 100 characters
                setTimeout(() => {
                    textPreview.textContent = 'File ready for analysis';
                }, 1000);
            };
            reader.readAsDataURL(file);
        }

        submitBtn.addEventListener('click', async () => {
            const question = questionInput.value.trim();
            
            if (!question) {
                showError('Please enter your question or what you need help with.');
                return;
            }

            loading.style.display = 'block';
            responseArea.style.display = 'none';
            errorMessage.style.display = 'none';
            successMessage.style.display = 'none';
            submitBtn.disabled = true;

            try {
                const formData = new FormData();
                formData.append('question', question);
                
                if (currentFileData) {
                    formData.append('file_data', currentFileData);
                    formData.append('file_name', currentFileName);
                }

                const response = await fetch('/api/assist', {
                    method: 'POST',
                    body: formData
                });

                const data = await response.json();

                if (data.success) {
                    showResponse(data.response);
                    showSuccess('AI assistance generated successfully!');
                } else {
                    showError(data.error || 'An error occurred while processing your request.');
                }
            } catch (error) {
                showError('Network error. Please check your connection and try again.');
            } finally {
                loading.style.display = 'none';
                submitBtn.disabled = false;
            }
        });

        function showResponse(content) {
            responseContent.innerHTML = content.replace(/\n/g, '<br>');
            responseArea.style.display = 'block';
        }

        function showError(message) {
            errorMessage.textContent = message;
            errorMessage.style.display = 'block';
        }

        function showSuccess(message) {
            successMessage.textContent = message;
            successMessage.style.display = 'block';
        }

        // Allow Enter key with Ctrl to submit
        questionInput.addEventListener('keydown', (e) => {
            if (e.ctrlKey && e.key === 'Enter') {
                submitBtn.click();
            }
        });
    </script>
</body>
</html>
"""

@app.route('/')
def home():
    """Serve the main web interface"""
    return render_template_string(HTML_TEMPLATE)

@app.route('/api/assist', methods=['POST'])
async def assist():
    """API endpoint to handle assignment assistance requests"""
    try:
        data = request.form
        question = data.get('question', '').strip()
        file_data = data.get('file_data')
        file_name = data.get('file_name', '')

        if not question:
            return jsonify({
                'success': False,
                'error': 'Please provide a question or description of what you need help with.'
            }), 400

        extracted_text = ""
        if file_data and file_name:
            # Process uploaded file
            file_extension = os.path.splitext(file_name)[1]
            file_bytes = base64.b64decode(file_data)
            
            processing_result = assistant.process_uploaded_file(file_bytes, file_extension)
            
            if not processing_result['success']:
                return jsonify({
                    'success': False,
                    'error': f"Unable to process the uploaded file. Please make sure it's a supported format and contains readable text."
                }), 400
            
            extracted_text = processing_result['text']
            logger.info(f"Processed file: {file_name}, extracted {len(extracted_text)} characters")

        # Get AI response
        prompt = assistant.create_assistant_prompt(question, extracted_text)
        ai_response = await assistant.get_ai_response(prompt)

        logger.info(f"Generated AI response for question: {question[:100]}...")

        return jsonify({
            'success': True,
            'response': ai_response,
            'question': question,
            'file_processed': bool(file_data)
        })

    except Exception as e:
        logger.error(f"Error in assist endpoint: {e}")
        return jsonify({
            'success': False,
            'error': 'An internal server error occurred. Please try again later.'
        }), 500

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'service': 'AI Assignment Assistant',
        'version': '1.0.0'
    })

@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Endpoint not found'}), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({'error': 'Internal server error'}), 500

if __name__ == '__main__':
    # Check if OpenAI API key is set
    if not app.config['OPENAI_API_KEY'] or app.config['OPENAI_API_KEY'] == 'your-openai-api-key-here':
        logger.error("OPENAI_API_KEY not set. Please set it in your environment variables or .env file")
        exit(1)
    
    logger.info("Starting AI Assignment Assistant Web Service...")
    app.run(
        host='0.0.0.0',
        port=app.config['PORT'],
        debug=app.config['DEBUG']
    )