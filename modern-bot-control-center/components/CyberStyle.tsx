
import React from 'react';
import { BotState, InternalModule } from '../types';

interface Props {
  mainBot: BotState;
  relayBot: BotState;
  modules: InternalModule[];
  onGlobalAction: (action: 'start' | 'stop' | 'restart') => void;
}

const CyberStyle: React.FC<Props> = ({ mainBot, relayBot, modules, onGlobalAction }) => {
  return (
    <div className="bg-[#050505] text-[#00ff9f] font-mono border border-[#00ff9f]/20 rounded-lg p-6 md:p-10 shadow-[0_0_50px_rgba(0,255,159,0.05)] animate-in fade-in duration-1000">
      {/* HUD-like header */}
      <header className="border-b border-[#00ff9f]/30 pb-6 mb-10 flex flex-col md:flex-row justify-between items-end">
        <div>
          <h1 className="text-4xl font-black italic tracking-tighter uppercase text-white mb-2">
            TELEGRAM <span className="text-[#00ff9f]">OS v4.0</span>
          </h1>
          <div className="flex gap-4 text-[10px] opacity-70">
            <span>SYS_STATUS: OPTIMAL</span>
            <span>UPLINK: SECURE</span>
            <span>ENCRYPTION: AES-256</span>
          </div>
        </div>
        <div className="flex gap-2 mt-6 md:mt-0">
          <button onClick={() => onGlobalAction('start')} className="border border-[#00ff9f] px-6 py-2 hover:bg-[#00ff9f] hover:text-black transition-all font-bold tracking-widest text-xs uppercase">Init_All</button>
          <button onClick={() => onGlobalAction('stop')} className="border border-rose-500 text-rose-500 px-6 py-2 hover:bg-rose-500 hover:text-black transition-all font-bold tracking-widest text-xs uppercase">Purge_All</button>
        </div>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-10">
        {[mainBot, relayBot].map((bot, i) => (
          <div key={i} className="relative overflow-hidden border border-[#00ff9f]/20 p-6 bg-[#0a0a0a]">
            {/* Cyber Corner Decals */}
            <div className="absolute top-0 right-0 w-8 h-8 border-t-2 border-r-2 border-[#00ff9f]"></div>
            
            <div className="flex justify-between mb-8">
              <div>
                <h2 className="text-lg font-bold text-white tracking-widest">{bot.name}</h2>
                <p className="text-[10px] opacity-40">{bot.filename}</p>
              </div>
              <div className={`px-2 py-1 text-[10px] border ${bot.status === 'running' ? 'border-[#00ff9f] text-[#00ff9f]' : 'border-rose-500 text-rose-500'}`}>
                {bot.status.toUpperCase()}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-px bg-[#00ff9f]/20">
              {['START', 'PAUSE', 'RESTART', 'KILL'].map(action => (
                <button key={action} className="bg-[#050505] py-3 text-[10px] font-bold hover:bg-[#00ff9f] hover:text-black transition-colors">
                  {`// ${action}`}
                </button>
              ))}
            </div>
          </div>
        ))}

        <div className="lg:col-span-2">
          <div className="border border-[#00ff9f]/20 p-6 bg-[#0a0a0a]">
            <h3 className="text-xs font-bold mb-6 text-white bg-[#00ff9f]/20 px-3 py-1 inline-block">SYSTEM_LOGS::INTERNAL_MODULES</h3>
            <div className="space-y-4">
              {modules.map((m, i) => (
                <div key={i} className="grid grid-cols-1 md:grid-cols-12 gap-4 items-center border-l-2 border-[#00ff9f] pl-4 py-2 hover:bg-white/5 transition-colors">
                  <div className="md:col-span-4">
                    <p className="text-[10px] opacity-50">{m.subType}</p>
                    <h4 className="font-bold text-sm tracking-widest">{m.name}</h4>
                  </div>
                  <div className="md:col-span-3">
                    <span className="text-emerald-400 text-xs animate-pulse-soft">▶ {m.status}</span>
                  </div>
                  <div className="md:col-span-5 text-[10px] opacity-40 italic">
                    {`[INFO] ${m.lastRecord}`}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
      
      {/* Decorative Matrix Background Effect could go here if using canvas, keeping it simple for now */}
      <footer className="mt-10 pt-4 border-t border-[#00ff9f]/10 text-[8px] flex justify-between opacity-30">
        <span>ESTABLISHING_QUORUM... OK</span>
        <span>LATENCY: 12ms</span>
      </footer>
    </div>
  );
};

export default CyberStyle;
