import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { ConfigProvider, theme } from 'antd';
import { Layout } from './components/Layout/Layout';
import { ChatPage } from './pages/ChatPage';
import { DocumentPage } from './pages/DocumentPage';

function App() {
  return (
    <ConfigProvider
      theme={{
        algorithm: theme.darkAlgorithm,
        token: {
          colorPrimary: '#3b82f6',
          colorBgContainer: '#1e293b',
          colorBgElevated: '#334155',
          colorText: '#f8fafc',
          colorTextSecondary: '#94a3b8',
          borderRadius: 8,
          fontFamily: "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        },
        components: {
          Table: {
            colorBgContainer: 'rgba(30, 41, 59, 0.5)',
            colorText: '#f8fafc',
            headerBg: 'rgba(15, 23, 42, 0.8)',
            borderColor: 'rgba(255, 255, 255, 0.1)',
          },
          Input: {
            colorBgContainer: 'rgba(255, 255, 255, 0.05)',
            colorBorder: 'rgba(255, 255, 255, 0.15)',
            colorText: '#f8fafc',
            colorTextPlaceholder: 'rgba(255, 255, 255, 0.4)',
          },
          Button: {
            colorBgContainer: 'rgba(255, 255, 255, 0.05)',
            colorBorder: 'rgba(255, 255, 255, 0.15)',
          },
          Modal: {
            contentBg: 'rgba(30, 41, 59, 0.95)',
            headerBg: 'rgba(30, 41, 59, 0.95)',
          },
          Dropdown: {
            colorBgElevated: 'rgba(30, 41, 59, 0.95)',
          },
        },
      }}
    >
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Layout />}>
            <Route index element={<Navigate to="/chat" replace />} />
            <Route path="chat" element={<ChatPage />} />
            <Route path="chat/:sessionId" element={<ChatPage />} />
            <Route path="documents" element={<DocumentPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ConfigProvider>
  );
}

export default App;
