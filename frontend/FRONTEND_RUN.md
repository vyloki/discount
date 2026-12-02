Frontend Run & Deploy Guide

This document explains how to run and build the Next.js frontend shipped in `frontend/`.

Prerequisites
- Docker installed (optional, recommended if you don't have Node/npm locally)
- Node.js >= 18 and npm (if running locally)

Local development
1. Install dependencies:

   npm install

2. Run dev server:

   npm run dev

Production build (locally)
1. Install dependencies and build:

   npm ci
   npm run build

2. Start production server:

   npm run start

Using Docker (recommended if you don't have Node/npm)
1. Build the image (from repo root):

   docker build -t discount-hunter-frontend -f frontend/Dockerfile .

2. Run container:

   docker run -p 3000:3000 discount-hunter-frontend

Deployment
- Vercel: Recommended for Next.js projects. Connect the `frontend/` folder or repo root and set the framework to Next.js.
- Docker: Build the image above and push to your registry, then deploy to any container host (AWS ECS, GCP Cloud Run, DigitalOcean App Platform).

Notes
- This project uses Next.js 16 (app router). If you plan static export, run `next export` after build; not all apps support full static export depending on runtime usage.
- If you hit dependency/build errors, inspect `frontend/package.json` and ensure your Node.js version is compatible with Next 16 and React 19.
