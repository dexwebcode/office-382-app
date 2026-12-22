import ProjectTabs from './components/ProjectTabs/ProjectTabs';
import TitleBar from './components/TitleBar/TitleBar';
export default function App() {
  return (
    <div style={{ height: '100vh', display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      <TitleBar />
      <div style={{ flex: 1, overflow: 'auto' }}>
            <ProjectTabs />
      </div>
    </div>
  );
}