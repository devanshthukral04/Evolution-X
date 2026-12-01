import { ImageResponse } from "next/og";

export const size = { width: 64, height: 64 };
export const contentType = "image/png";

export default function Icon() {
  return new ImageResponse(
    <div style={{
      width: 64, height: 64, display: "flex", alignItems: "center", justifyContent: "center",
      backgroundColor: "#0b1822", color: "#30e5d1", border: "2px solid #3a8180",
      borderRadius: 14, fontSize: 42, fontWeight: 700,
    }}>X</div>,
    size,
  );
}
