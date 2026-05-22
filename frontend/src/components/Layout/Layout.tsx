import { Outlet } from 'react-router-dom';
import { Header } from './Header';
import { Sidebar } from './Sidebar';
import { DegradationBanner } from '../Common/DegradationBanner';

export function Layout() {
  return (
    <div className="h-screen flex flex-col bg-transparent">
      <Header />
      <DegradationBanner />
      <div className="flex-1 flex overflow-hidden">
        <Sidebar />
        <main className="flex-1 overflow-hidden">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
