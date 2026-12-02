import "./globals.css";

export const metadata = { title: "Goalcast", description: "Daily match predictions" };

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}