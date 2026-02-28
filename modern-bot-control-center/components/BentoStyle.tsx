
import React from 'react';
import { BotState, InternalModule } from '../types';

interface Props {
  mainBot: BotState;
  relayBot: BotState;
  modules: InternalModule[];
  onGlobalAction: (action: 'start' | 'stop' | 'restart') => void;
}

const BentoStyle: React.FC<Props> = ({ mainBot, relayBot, modules, onGlobalAction }) => {
  const StatusBadge = ({ status }: { status: string }) => (
    <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider ${
      status === 'running' ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'
    }`}>
      {status === 'running' ? 'Active' : 'Stopped'}
    </span>
  );

  return (
    <div className="animate-in fade-in slide-in-from-bottom-4 duration-700">
      <header className="mb-8 text-center">
        <h1 className="text-3xl font-extrabold tracking-tight text-slate-900">Telegram Control <span className="text-blue-600">Center</span></h1>
        <p className="text-slate-500 mt-1">Real-time signal management system</p>
      </header>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Global Controls Bento */}
        <div className="bg-white p-6 rounded-[2rem] shadow-sm border border-slate-100 flex flex-col justify-between">
          <div>
            <h3 className="text-sm font-bold text-slate-400 uppercase tracking-widest mb-4">Master Control</h3>
            <div className="flex gap-2">
              <button onClick={() => onGlobalAction('start')} className="flex-1 bg-emerald-500 hover:bg-emerald-600 text-white font-bold py-3 rounded-2xl transition-all active:scale-95 shadow-lg shadow-emerald-200">START</button>
              <button onClick={() => onGlobalAction('stop')} className="flex-1 bg-rose-500 hover:bg-rose-600 text-white font-bold py-3 rounded-2xl transition-all active:scale-95 shadow-lg shadow-rose-200">STOP</button>
            </div>
            <button onClick={() => onGlobalAction('restart')} className="w-full mt-2 bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold py-3 rounded-2xl transition-all">RESTART ALL</button>
          </div>
        </div>

        {/* Bot Cards */}
        {[mainBot, relayBot].map((bot, idx) => (
          <div key={idx} className="bg-white p-6 rounded-[2rem] shadow-sm border border-slate-100 group hover:border-blue-200 transition-all">
            <div className="flex justify-between items-start mb-6">
              <div>
                <h2 className="text-xl font-bold text-slate-800">{bot.name}</h2>
                <p className="text-xs text-slate-400 font-mono">{bot.filename}</p>
              </div>
              <StatusBadge status={bot.status} />
            </div>
            <div className="grid grid-cols-2 gap-2 mt-auto">
              <button className="bg-slate-50 hover:bg-blue-50 hover:text-blue-600 py-2 rounded-xl text-xs font-bold transition-colors">START</button>
              <button className="bg-slate-50 hover:bg-blue-50 hover:text-blue-600 py-2 rounded-xl text-xs font-bold transition-colors">PAUSE</button>
              <button className="bg-slate-50 hover:bg-blue-50 hover:text-blue-600 py-2 rounded-xl text-xs font-bold transition-colors">RESTART</button>
              <button className="bg-slate-50 hover:bg-rose-50 hover:text-rose-600 py-2 rounded-xl text-xs font-bold transition-colors">TERMINATE</button>
            </div>
          </div>
        ))}

        {/* Logic Layer Bento - Large */}
        <div className="md:col-span-3 bg-slate-900 p-8 rounded-[2.5rem] shadow-xl text-white">
          <h3 className="text-sm font-bold text-slate-500 uppercase tracking-widest mb-6">Internal Systems Architecture</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
            {modules.map((m, i) => (
              <div key={i} className="bg-white/5 border border-white/10 p-5 rounded-3xl hover:bg-white/10 transition-colors">
                <div className="flex items-center gap-4 mb-3">
                  <div className="w-10 h-10 rounded-2xl bg-blue-600 flex items-center justify-center font-bold text-lg">
                    {i === 0 ? 'D' : 'A'}
                  </div>
                  <div>
                    <h4 className="font-bold text-lg leading-tight">{m.name} <span className="text-slate-500 font-medium text-sm">({m.subType})</span></h4>
                    <p className="text-emerald-400 text-xs font-mono mt-1">● {m.status}</p>
                  </div>
                </div>
                <div className="pt-3 border-t border-white/5">
                  <p className="text-[10px] text-slate-400 uppercase font-bold tracking-tighter mb-1">Last Log Entry</p>
                  <p className="text-xs text-slate-300 font-mono italic opacity-70">{m.lastRecord}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

export default BentoStyle;
