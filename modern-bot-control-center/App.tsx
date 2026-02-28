
import React, { useState, useEffect } from 'react';
import { UIStyle, BotState, InternalModule } from './types';
import GlassStyle from './components/GlassStyle';
import BentoStyle from './components/BentoStyle';
import CyberStyle from './components/CyberStyle';

const App: React.FC = () => {
  const [style, setStyle] = useState<UIStyle>(UIStyle.BENTO);
  
  // Simulated State
  const [mainBot, setMainBot] = useState<BotState>({
    name: '主信号 Bot',
    filename: 'main.py',
    status: 'running',
    lastActionTime: '2023-10-24 14:20:01'
  });

  const [relayBot, setRelayBot] = useState<BotState>({
    name: '中继 Relay',
    filename: 'relay_main.py',
    status: 'running',
    lastActionTime: '2023-10-24 14:19:45'
  });

  const modules: InternalModule[] = [
    { 
      name: '数据获取', 
      subType: 'GMGN K线', 
      status: '运行中 (随主 Bot)', 
      lastRecord: '无记录 (或 Bot 未产生日志)' 
    },
    { 
      name: '数据分析', 
      subType: '策略引擎', 
      status: '运行中 (随主 Bot)', 
      lastRecord: '无记录 (或 Bot 未运行外源性爆发策略)' 
    }
  ];

  const handleGlobalAction = (action: 'start' | 'stop' | 'restart') => {
    const statusMap = { start: 'running', stop: 'stopped', restart: 'running' } as const;
    setMainBot(prev => ({ ...prev, status: statusMap[action] }));
    setRelayBot(prev => ({ ...prev, status: statusMap[action] }));
  };

  return (
    <div className="min-h-screen transition-colors duration-500">
      {/* Style Switcher Floating Bar */}
      <div className="fixed top-6 left-1/2 -translate-x-1/2 z-50 flex bg-white/80 backdrop-blur-md border border-gray-200 p-1 rounded-full shadow-lg">
        {[
          { id: UIStyle.BENTO, label: 'Modern Bento' },
          { id: UIStyle.GLASS, label: 'Glassmorphism' },
          { id: UIStyle.CYBER, label: 'Cyber Dark' }
        ].map(s => (
          <button
            key={s.id}
            onClick={() => setStyle(s.id)}
            className={`px-4 py-1.5 rounded-full text-xs font-semibold transition-all ${
              style === s.id 
                ? 'bg-blue-600 text-white shadow-sm' 
                : 'text-gray-500 hover:text-gray-900'
            }`}
          >
            {s.label}
          </button>
        ))}
      </div>

      {/* Render selected style */}
      <main className="pt-24 pb-12 px-4 max-w-6xl mx-auto">
        {style === UIStyle.GLASS && (
          <GlassStyle 
            mainBot={mainBot} 
            relayBot={relayBot} 
            modules={modules} 
            onGlobalAction={handleGlobalAction}
          />
        )}
        {style === UIStyle.BENTO && (
          <BentoStyle 
            mainBot={mainBot} 
            relayBot={relayBot} 
            modules={modules} 
            onGlobalAction={handleGlobalAction}
          />
        )}
        {style === UIStyle.CYBER && (
          <CyberStyle 
            mainBot={mainBot} 
            relayBot={relayBot} 
            modules={modules} 
            onGlobalAction={handleGlobalAction}
          />
        )}
      </main>

      {/* Persistent Note */}
      <div className="fixed bottom-4 left-1/2 -translate-x-1/2 text-[10px] text-gray-400 font-medium">
        提示：此面板仅管理由它启动的进程；在终端手动开启的 Bot / Relay 不受此控制。
      </div>
    </div>
  );
};

export default App;
