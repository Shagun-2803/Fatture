FROM node:22-alpine

WORKDIR /app

# Install dependencies
COPY package*.json ./
RUN npm ci --no-audit --no-fund

# Copy project files
COPY . .

# Start development server
CMD ["npm", "start"] 