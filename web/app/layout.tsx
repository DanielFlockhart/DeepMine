import "./theme.css";
export const metadata = {
  title: "DeepMine • Competition console",
  description: "Train, compete and watch Minecraft PvP agents.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
