require("dotenv").config();
const express = require("express");
const cors = require("cors");

const app = express();
const PORT = process.env.PORT || 4002;

app.use(cors());
app.use(express.json({ limit: "2mb" }));

app.get("/health", (_req, res) => {
  res.json({ service: "content-service", status: "ok", port: Number(PORT) });
});

app.listen(PORT, () => {
  console.log(`content-service running on http://localhost:${PORT}`);
});