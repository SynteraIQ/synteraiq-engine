# API Folder Naming Options

## Current: `/api`
**Pros**: 
- Short, clear
- Industry standard
- Everyone knows it's REST API
**Cons**: 
- Generic

## Alternative Options:

### Option 1: `/gateway`
```
gateway/
├── routers/
├── services/
└── core/
```
**Pros**: Indicates API Gateway pattern
**Cons**: Might imply only routing, not business logic

### Option 2: `/backend`
```
backend/
├── routers/
├── services/
└── core/
```
**Pros**: Clear it's the backend
**Cons**: Too generic, everything is backend

### Option 3: `/server`
```
server/
├── routers/
├── services/
└── core/
```
**Pros**: Simple, clear
**Cons**: Could mean many things

### Option 4: `/services`
```
services/
├── api/
├── business/
└── data/
```
**Pros**: Service-oriented
**Cons**: Conflicts with current services subfolder

### Option 5: Keep `/api` (Recommended)
**Why**:
- It's the industry standard
- FastAPI projects use `/api`
- Clear purpose
- Short and memorable
- No confusion

## Recommendation: Keep `/api`
- Everyone understands it
- Follows conventions
- Contains all API logic (routes, services, persistence)