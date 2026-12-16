# NovaChat — AI-Powered Conversational Assistant

NovaChat is a full-stack AI chatbot built with **React, FastAPI, and Groq**. It provides an interactive conversational experience with guest access, persistent chat history, and AI-generated responses.

The project was developed to explore practical AI application engineering, backend architecture, LLM integration, database persistence, and production deployment.

**Live Demo:** [https://novachat-portfolio.vercel.app](https://novachat-portfolio.vercel.app)  
**GitHub Repository:** [https://github.com/Arishakhan2820/NovaChat](https://github.com/Arishakhan2820/NovaChat)

---

## Features

### AI-Powered Conversations
- Generate AI responses using the Groq API.
- Integrated with `openai/gpt-oss-120b`.
- OpenAI-compatible API client architecture.
- Supports multi-turn conversations with conversation history.

### Chat Management
- Guest-first access without requiring registration to start chatting.
- Create new conversations.
- Continue previous conversations.
- Persist chat messages and conversation history.
- Restore conversations after refreshing the page.

### Chat Interface
- Modern React-based interface.
- Markdown rendering for readable AI responses.
- GitHub Flavored Markdown support, including tables.
- Responsive conversational layout.

### Backend and Database
- FastAPI backend with structured API routes.
- SQLAlchemy database integration.
- SQLite support for local development.
- PostgreSQL connection support for hosted environments.
- Guest session management and chat persistence.

### AI and ML Engineering
The project also includes document-processing and RAG-related components developed during its earlier stages:

- Text embeddings using `all-MiniLM-L6-v2`.
- ONNX Runtime optimization for embedding inference.
- Chroma vector database integration.
- Document retrieval and RAG-related backend modules.

**Deployment note:** The current public production version runs in general chatbot mode. Document/RAG functionality is disabled in the Vercel production configuration and should not be considered an active public feature.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React, Vite, JavaScript |
| Backend | Python, FastAPI |
| LLM Integration | Groq API |
| AI Model | `openai/gpt-oss-120b` |
| API Client | OpenAI-compatible Python client |
| Database ORM | SQLAlchemy |
| Local Database | SQLite |
| Hosted Database Support | PostgreSQL, Psycopg 3 |
| Embeddings | Sentence Transformers / ONNX Runtime |
| Vector Database | ChromaDB |
| Markdown | React Markdown, remark-gfm |
| Deployment | Vercel |
| Version Control | Git and GitHub |

---

## Architecture

NovaChat follows a frontend-backend architecture.

```text
                 USER
                   |
                   v
          REACT + VITE FRONTEND
                   |
                   | HTTP Requests
                   v
             FASTAPI BACKEND
                   |
          +--------+---------+
          |                  |
          v                  v
     GROQ API           DATABASE
          |             SQLite /
          |             PostgreSQL
          v
     AI RESPONSE
          |
          v
    FRONTEND DISPLAY
```

The frontend handles the chat interface and user interactions. The FastAPI backend manages API requests, guest sessions, conversations, database operations, and communication with the Groq API.

---

## Project Structure

```text
NovaChat/
│
├── backend/
│   ├── app/
│   │   ├── api/             # API routes
│   │   ├── ml/              # ML and embedding components
│   │   ├── services/        # Application and AI services
│   │   ├── database.py      # Database configuration
│   │   ├── config.py        # Application settings
│   │   └── main.py          # FastAPI application
│   │
│   ├── tests/               # Backend tests
│   └── requirements.txt     # Python dependencies
│
├── frontend/
│   ├── src/
│   │   ├── components/      # Reusable UI components
│   │   ├── pages/           # Application pages
│   │   ├── services/        # Frontend API integration
│   │   └── ...              # Other frontend modules
│   │
│   ├── package.json
│   └── vite.config.js
│
└── README.md
```

*The structure above highlights the main application areas; individual module names may evolve as the project develops.*

---

## How It Works

1. A user opens NovaChat and starts a guest session.
2. The React frontend communicates with the FastAPI backend.
3. The backend creates or retrieves the conversation.
4. User messages are processed by the backend.
5. The backend sends the conversation context to the Groq API.
6. The AI model generates a response.
7. The response is returned to the frontend and displayed.
8. Conversation data is stored in the configured database so it can be retrieved later.

---

## Local Setup

### Prerequisites

- Python 3.11+ (the project was developed using Python 3.13).
- Node.js.
- npm.
- A Groq API key.

### 1. Clone the Repository

```bash
git clone https://github.com/Arishakhan2820/NovaChat.git
cd NovaChat
```

### 2. Set Up the Backend

```bash
cd backend

python -m venv .venv
```

Activate the virtual environment.

**Windows PowerShell:**

```powershell
.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create a `.env` file using the project's environment example and configure the required settings.

Example configuration:

```env
LLM_PROVIDER=groq
LLM_MODEL=openai/gpt-oss-120b
GROQ_API_KEY=your_groq_api_key
```

Do not commit your real API keys or database credentials.

Start the backend:

```bash
python -m uvicorn app.main:app --app-dir . --port 8001
```

### 3. Set Up the Frontend

Open another terminal:

```bash
cd frontend
npm install
```

Configure the frontend API URL in its environment file:

```env
VITE_API_BASE_URL=http://127.0.0.1:8001/api
```

Start the development server:

```bash
npm run dev
```

Open:

```text
http://localhost:5173
```

---

## Deployment

NovaChat's public frontend and backend deployment use Vercel.

The production configuration uses environment variables for external services and database connectivity.

Important deployment considerations:

- API keys must remain server-side.
- Database credentials must be configured in the correct Vercel environment.
- Production data should use persistent external database storage.
- Serverless filesystem storage must not be treated as permanent storage.
- Changes to environment variables require a new deployment to take effect.

**Live Production URL:**  
https://novachat-portfolio.vercel.app

---

## Challenges and Engineering Improvements

Building NovaChat involved solving several practical development and deployment problems.

### 1. LLM Provider Integration

**Challenge:** Connecting the frontend chat experience to an external language model while keeping API credentials out of the browser.

**Solution:** Integrated Groq through the backend using an OpenAI-compatible client. Provider settings and model configuration are managed through environment variables.

### 2. Guest Sessions and Conversation Persistence

**Challenge:** Allowing visitors to use the chatbot without creating an account while maintaining their conversations.

**Solution:** Implemented guest-session creation and backend-managed conversation persistence. The frontend retains the guest session identifier so it can continue communicating with the backend.

### 3. Database Compatibility in Deployment

**Challenge:** Local SQLite storage and serverless deployment environments have different filesystem and persistence limitations.

**Solution:** Added PostgreSQL connection support using Psycopg 3 and SQLAlchemy URL normalization. Production configuration must use a persistent external database rather than a local SQLite file.

### 4. ONNX and Model Cache Compatibility

**Challenge:** ML model initialization and cache paths can behave differently in serverless Linux environments.

**Solution:** Improved the ONNX model cache configuration and addressed Linux dependency compatibility, including the tokenizers package version.

### 5. Markdown Table Rendering

**Challenge:** Markdown tables were not being interpreted correctly by the frontend renderer.

**Solution:** Integrated `remark-gfm` with React Markdown and added rendering tests.

### 6. Long AI Responses

**Challenge:** Detecting incomplete responses when the language model reaches its generation-token limit.

**Solution:** Improved backend response handling to identify potential truncation and make it easier to diagnose incomplete generations.

### 7. Production Database Configuration

**Challenge:** A Vercel serverless runtime attempted to create a local SQLite directory inside its read-only deployment filesystem.

**Solution:** Configured the production database environment to use the external PostgreSQL connection instead of relying on local serverless filesystem storage.

---

## Testing and Quality

The project includes backend and frontend tests, alongside production build and code-quality checks.

Areas covered during development include:

- Guest session creation.
- Chat and conversation workflows.
- LLM provider configuration.
- Database connection behavior.
- RAG and embedding-related components.
- Markdown rendering.
- Frontend production builds.

---

## Future Improvements

Potential areas for further development:

- Re-enable document upload and RAG in production.
- Add document-level source citations and retrieval evaluation.
- Improve conversation management and user account features.
- Expand automated integration testing.
- Add monitoring and production error reporting.

---

## Project Purpose

NovaChat was built as a practical AI engineering portfolio project to demonstrate the integration of large language models with a full-stack web application.

It reflects hands-on work in:

- LLM API integration.
- Backend development.
- Database architecture.
- AI/ML components and embeddings.
- Frontend-backend communication.
- Debugging and deployment.
- Testing and production configuration.

**Developed by:** [Arishakhan2820](https://github.com/Arishakhan2820)
