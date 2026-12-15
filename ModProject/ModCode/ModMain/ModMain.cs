using System;
using UnhollowerRuntimeLib;
using UnityEngine;

namespace MOD_GGBH01
{
    public class ModMain
    {
        private TimerCoroutine corUpdate;
        private TimerCoroutine corBridge;
        private bool godMode;

        public void Init()
        {
            try
            {
                ClassInjector.RegisterTypeInIl2Cpp<CheatWindow>();
                g.root.AddComponent<CheatWindow>();
            }
            catch (Exception ex)
            {
                Debug.LogError("[GGBH01] UI init failed: " + ex);
            }

            corUpdate = g.timer.Frame(new Action(OnUpdate), 1, true);
            try
            {
                BridgeServer.Start();
                corBridge = g.timer.Frame(new Action(BridgeTick), 1, true);
            }
            catch (Exception ex)
            {
                Debug.LogError("[GGBH01] bridge init failed: " + ex);
            }
            Debug.Log("[GGBH01] Mod v30 loaded! (ui_snapshot/ui_click 支持 UIEventListener 指针元素 kind=pointer; v29: ui_get/ui_set/ui_members/ui_invoke + __ref; v28: path engine + members + battle_units + DynInt describe; v27: set_attr/attrs/set/remove_item/god) Insert=UI, F1=data F2=exp F3=immortalPoint F4=daodian F5=money F6=godMode, bridge=" + (BridgeServer.IsRunning ? BridgeServer.Port.ToString() : "off"));
        }

        public void Destroy()
        {
            try { BridgeServer.Stop(); } catch { }
            if (corBridge != null)
            {
                g.timer.Stop(corBridge);
                corBridge = null;
            }
            if (corUpdate != null)
            {
                g.timer.Stop(corUpdate);
                corUpdate = null;
            }
            InputGate.BlockGame = false;
            GameInputSuppressor.Set(false);
        }

        private void BridgeTick()
        {
            try
            {
                BridgeServer.Pump();
                CompanionBridge.Tick();
            }
            catch (Exception ex)
            {
                Debug.LogError("[GGBH01] bridge tick error: " + ex);
            }
        }

        private void OnUpdate()
        {
            try
            {
                if (InputGate.BlockGame) return;
                if (Input.GetKeyDown(KeyCode.F1)) Dump();
                else if (Input.GetKeyDown(KeyCode.F2)) CheatOps.AddExp(100000);
                else if (Input.GetKeyDown(KeyCode.F3)) CheatOps.AddImmortalPoint(1000);
                else if (Input.GetKeyDown(KeyCode.F4)) CheatOps.AddAbilityPoint(1000);
                else if (Input.GetKeyDown(KeyCode.F5)) CheatOps.RewardMoney(100000);
                else if (Input.GetKeyDown(KeyCode.F6)) ToggleGod();
            }
            catch (Exception ex)
            {
                Debug.LogError("[GGBH01] Error: " + ex);
            }
        }

        private void ToggleGod()
        {
            godMode = !godMode;
            Debug.Log("[GGBH01] godMode = " + godMode);
            CheatOps.Tip("无敌模式: " + (godMode ? "开启" : "关闭"));
            if (godMode) CheatOps.GodStats();
        }

        private void Dump()
        {
            WorldUnitDynData dyn = CheatOps.Dyn();
            if (dyn == null) { CheatOps.Tip("没有玩家角色，请先进入存档"); return; }
            string msg = "hp=" + dyn.hp.baseValue + "/" + dyn.hpMax.baseValue
                + " 闃插尽=" + dyn.defense.baseValue
                + " 缁忛獙=" + dyn.exp.baseValue
                + " 浠欏姏鐐?" + dyn.immortalPoint.baseValue
                + " 閬撶偣=" + dyn.abilityPoint.baseValue;
            Debug.Log("[GGBH01] " + msg);
            CheatOps.Tip(msg);
        }
    }
}
