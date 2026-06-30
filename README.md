# AI Med Insight Backend

A backend service for medical data analysis and insights platform.

## Overview

Med Insight Backend provides API endpoints for processing, analyzing, and retrieving medical data and insights. The service is designed to support healthcare applications with robust data handling and analytical capabilities.

## Features

- Medical data processing and management
- Data validation and normalization
- RESTful API for client applications
- Secure data handling
- Error handling and logging

## Prerequisites

- Python 3.8+
- pip or poetry (for dependency management)
- Required dependencies listed in `requirements.txt`

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd med_insight/backend
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Configure environment variables:
```bash
cp .env.example .env
# Edit .env with your configuration
```

## Running the Application

Start the development server:
```bash
python manage.py runserver
```

See `docs/authorization.md` for the MyID/DHP SSO login flow and the dev login.
