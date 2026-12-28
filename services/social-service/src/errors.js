class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function errorHandler(error, req, res, next) {
  if (res.headersSent) return next(error);
  if (error.type === 'entity.parse.failed')
    return res.status(400).json({ error: 'Invalid JSON body' });
  if (error.type === 'entity.too.large')
    return res.status(413).json({ error: 'Request body is too large' });
  if (error instanceof HttpError) return res.status(error.status).json({ error: error.message });
  // Log neither tokens, database URLs, request bodies, nor database error details.
  console.error('Request failed', {
    method: req.method,
    path: req.path,
    code: error.code || 'INTERNAL',
  });
  res.status(500).json({ error: 'Internal server error' });
}

module.exports = { HttpError, errorHandler };
