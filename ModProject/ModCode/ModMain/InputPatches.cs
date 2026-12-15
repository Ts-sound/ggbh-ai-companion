using System;
using UnhollowerBaseLib;
using UnityEngine;

namespace MOD_GGBH01
{
    public static class InputGate
    {
        public static bool BlockGame;
    }

    /// <summary>
    /// 面板显示期间屏蔽游戏输入，隐藏后恢复：
    /// 1. 停用 InputBase / g.input（InputMgr）组件；
    /// 2. 每帧清空 InputSDK 的静态按键状态；
    /// 3. 暂停 MapWorldMgr 的主更新协程（世界点击移动、键盘移动等都在这里轮询）。
    /// 注意：不要禁用 EventSystem / 输入模块，游戏 UIClickSounds 依赖它。
    /// </summary>
    public static class GameInputSuppressor
    {
        private static InputBase inputBase;
        private static InputMgr inputMgr;
        private static TimerCoroutine worldCor;
        private static Il2CppSystem.Action worldCorCall;
        private static bool worldPaused;
        private static bool active;

        public static void Set(bool on)
        {
            try
            {
                if (on)
                {
                    DisableGameInput();
                    ClearSdk();
                    PauseWorld();
                    if (!active)
                    {
                        active = true;
                        Debug.Log("[GGBH01] game input OFF InputBase=" + (inputBase != null) + " InputMgr=" + (inputMgr != null) + " worldPaused=" + worldPaused);
                    }
                }
                else
                {
                    RestoreWorld();
                    RestoreGameInput();
                    if (active)
                    {
                        active = false;
                        Debug.Log("[GGBH01] game input ON");
                    }
                }
            }
            catch (Exception ex)
            {
                Debug.LogError("[GGBH01] input suppress error: " + ex);
            }
        }

        private static void DisableGameInput()
        {
            if (inputBase == null)
            {
                try { inputBase = InputBase.instance; } catch { }
            }
            if (inputBase == null)
            {
                try { inputBase = UnityEngine.Object.FindObjectOfType<InputBase>(); } catch { }
            }
            if (inputBase != null && inputBase.enabled) inputBase.enabled = false;

            if (inputMgr == null)
            {
                try { inputMgr = g.input; } catch { }
            }
            if (inputMgr == null)
            {
                try { inputMgr = UnityEngine.Object.FindObjectOfType<InputMgr>(); } catch { }
            }
            if (inputMgr != null && inputMgr.enabled) inputMgr.enabled = false;
            try
            {
                if (inputMgr != null && inputMgr.inputControl != null && inputMgr.inputControl.enabled) inputMgr.inputControl.enabled = false;
            }
            catch { }
        }

        private static void RestoreGameInput()
        {
            try { if (inputBase != null) inputBase.enabled = true; } catch { }
            try { if (inputMgr != null) inputMgr.enabled = true; } catch { }
            try { if (inputMgr != null && inputMgr.inputControl != null) inputMgr.inputControl.enabled = true; } catch { }
            inputBase = null;
            inputMgr = null;
        }

        private static void ClearSdk()
        {
            try
            {
                InputSDK.downKey = InputButton.None;
                InputSDK.upKey = InputButton.None;
                InputSDK.pressKey = InputButton.None;
                InputSDK.lastDown = InputButton.None;
                InputSDK.lastUp = InputButton.None;
                InputSDK.m_frameTriggered = false;
                InputSDK.triggerHandle = false;
            }
            catch { }
        }

        private static void Noop() { }

        private static void PauseWorld()
        {
            if (worldPaused) return;
            try
            {
                if (g.scene == null) return;
                Il2CppSystem.Collections.Generic.List<SceneBase> list = g.scene.allScene;
                if (list == null) return;
                SceneMap map = null;
                for (int i = 0; i < list.Count; i++)
                {
                    SceneBase sb = list[i];
                    if (sb == null) continue;
                    SceneMap m = sb.TryCast<SceneMap>();
                    if (m != null) { map = m; break; }
                }
                if (map == null) return;
                MapWorldMgr w = map.world;
                if (w == null) return;
                TimerCoroutine cor = w.corUpdateCall;
                if (cor == null) return;
                worldCor = cor;
                worldCorCall = cor.call;
                cor.call = new Action(Noop);
                worldPaused = true;
                Debug.Log("[GGBH01] map world update paused");
            }
            catch (Exception ex)
            {
                Debug.Log("[GGBH01] pause world failed: " + ex.Message);
            }
        }

        private static void RestoreWorld()
        {
            if (!worldPaused) return;
            try
            {
                if (worldCor != null)
                {
                    worldCor.call = worldCorCall;
                    Debug.Log("[GGBH01] map world update resumed");
                }
            }
            catch (Exception ex)
            {
                Debug.Log("[GGBH01] resume world failed: " + ex.Message);
            }
            finally
            {
                worldCor = null;
                worldCorCall = null;
                worldPaused = false;
            }
        }
    }
}
