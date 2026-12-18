package catvisuals.ui;

import java.util.ArrayList;
import java.util.EnumMap;
import java.util.List;
import java.util.Locale;

import catvisuals.ui.component.SearchField;
import net.minecraft.client.gui.DrawContext;
import net.minecraft.client.gui.screen.Screen;
import net.minecraft.text.Text;
import org.lwjgl.glfw.GLFW;
import catvisuals.module.Module;
import catvisuals.module.ModuleCategory;
import catvisuals.CatVisuals;
import catvisuals.module.list.utility.ClientSettings;
import catvisuals.util.IMinecraft;
import catvisuals.util.cursor.CursorManager;
import catvisuals.util.render.helper.HoverUtil;
import catvisuals.util.render.math.Easing;
import catvisuals.util.render.msdf.Fonts;
import catvisuals.util.render.providers.ColorProvider;
import catvisuals.util.render.renderers.DrawUtil;

public class ClickGuiFrame extends Screen implements IMinecraft {
   private static long arrowCursor = 0;
   private static long ibeamCursor = 0;
   private static long handCursor = 0;

   private static void initCursors() {
      if (arrowCursor == 0) {
         arrowCursor = GLFW.glfwCreateStandardCursor(GLFW.GLFW_ARROW_CURSOR);
         ibeamCursor = GLFW.glfwCreateStandardCursor(GLFW.GLFW_IBEAM_CURSOR);
         handCursor = GLFW.glfwCreateStandardCursor(GLFW.GLFW_POINTING_HAND_CURSOR);
      }
   }

   private enum Tab {
      VISUALS("Visuals"),
      EFFECTS("Effects"),
      WORLD("World"),
      COSMETICS("Cosmetics"),
      UTILITIES("Utilities");

      final String title;

      Tab(String title) {
         this.title = title;
      }

      boolean accepts(Module module) {
         return this == group(module);
      }

      private static Tab group(Module module) {
         String name = module.getName().replaceAll("[^a-zA-Z0-9]", "").toLowerCase(Locale.ROOT);
         return switch (name) {
            case "animations", "aspectratio", "blockoverlay", "customhand", "itemphysics",
                 "scopeoverlay" -> VISUALS;
            case "chinahit", "cubes", "hitbubble", "hitcolor", "jumpcircles", "killeffect",
                 "lineglyphs", "particles", "shards", "trails" -> EFFECTS;
            case "fullbright", "shaderfog", "timechanger", "worldcustomizer", "worldparticles" -> WORLD;
            case "backswords", "chinaheads", "cosmetic", "nimbus", "wings" -> COSMETICS;
            case "crosshair", "hitsound", "interface", "itemoverlay", "keystrokes", "rendertweaks" -> UTILITIES;
            default -> module.getCategory() == ModuleCategory.RENDER ? VISUALS : UTILITIES;
         };
      }
   }

   private final EnumMap<Tab, Panel> panels = new EnumMap<>(Tab.class);
   private final SearchField searchField = new SearchField("Поиск");
   private final ThemeManagerWindow themeManager;
   private Tab activeTab = Tab.VISUALS;
   private boolean lightTheme;
   private boolean settingsOpen;
   private final ClientSettingsView settingsView = new ClientSettingsView();
   private float frameX, frameY, frameW, frameH, sidebar;

   public ClickGuiFrame() {
      super(Text.of("CatVisuals"));

      // Every tab owns a panel, including tabs with no matching modules.
      for (Tab tab : Tab.values()) {
         ModuleCategory category = tab == Tab.UTILITIES ? ModuleCategory.UTILITIES : ModuleCategory.RENDER;
         panels.put(tab, new Panel(category, this, tab::accepts));
      }

      this.themeManager = new ThemeManagerWindow(this);
      CatVisuals.getInstance().getModuleStorage().get(ClientSettings.class).applyGuiScale();
   }

   private float tabY(Tab tab) {
      return frameY + 42.0F + tab.ordinal() * 32.0F;
   }

   private boolean isOverTab(Tab tab, double mouseX, double mouseY) {
      return HoverUtil.isHovered(mouseX, mouseY, frameX + 8, tabY(tab), sidebar - 16, 28);
   }

   @Override
   public void render(DrawContext context, int mouseX, int mouseY, float delta) {
      CursorManager.reset();
      CursorManager.resetIBeam();
      CursorManager.resetClick();
      int windowWidth = mc.getWindow().getScaledWidth();
      int windowHeight = mc.getWindow().getScaledHeight();
      context.fill(0, 0, windowWidth, windowHeight, ColorProvider.rgba(9, 9, 13, 105.0F));
      lightTheme = CatVisuals.getInstance().getModuleStorage().get(ClientSettings.class).theme().is("Light");
      GlassStyle.setLightTheme(lightTheme);
      float panelWidth = Math.min(570.0F, Math.max(1.0F, windowWidth - 20.0F));
      float panelHeight = Math.min(350.0F, Math.max(1.0F, windowHeight - 34.0F));
      float panelTotalWidth = panelWidth;
      float startX = ((float)windowWidth - panelTotalWidth) / 2.0F;
      float panelY = ((float)windowHeight - panelHeight) / 2.0F;
      frameX = startX; frameY = panelY; frameW = panelWidth; frameH = panelHeight;
      sidebar = Math.min(116, panelWidth * 0.28F);
      GlassStyle.surface(frameX, frameY, frameW, frameH, 10, 1);
      for (Panel panel : panels.values()) {
         panel.setX(frameX + sidebar);
         panel.setY(frameY);
         panel.setWidth(frameW - sidebar);
         panel.setHeight(frameH);
      }
      if (settingsOpen) {
         settingsView.render(context, mouseX, mouseY, delta, frameX, frameY, frameW, frameH);
         drawControls(frameX, frameY, frameW, mouseX, mouseY);
         return;
      }
      int fg = lightTheme ? ColorProvider.rgba(55,50,75,255) : ColorProvider.rgba(241,239,250,255);
      int muted = lightTheme ? ColorProvider.rgba(90,85,110,255) : ColorProvider.rgba(155,150,170,255);
      DrawUtil.drawRound(frameX + sidebar - 1, frameY + 34, 1, Math.max(1,frameH - 44), 0.5F, ColorProvider.rgba(140,130,170,45));
      DrawUtil.drawText(Fonts.SFREGULAR.get(), "CatVisuals", frameX + 30, frameY + 11, fg, 10);
      drawControls(frameX, frameY, frameW, mouseX, mouseY);
      for (Tab tab : panels.keySet()) {
         float ty = tabY(tab);
         boolean selected = tab == activeTab;
         boolean hover = isOverTab(tab, mouseX, mouseY);
         if (selected || hover) DrawUtil.drawRound(frameX + 8, ty, sidebar - 16, 28, 6, ColorProvider.rgba(121,85,237,selected ? 75 : 25));
         if (selected) DrawUtil.drawRound(frameX + 9, ty + 7, 2, 14, 1, ColorProvider.rgba(121,85,237,255));
         if (hover) CursorManager.requestHand();
         DrawUtil.drawRound(frameX + 17, ty + 11, 6, 6, 2, selected ? ColorProvider.rgba(160,130,255,255) : muted);
         DrawUtil.drawText(Fonts.SFREGULAR.get(), tab.title, frameX + 29, ty + 10, selected ? fg : muted, 9);
      }
      float profileY = frameY + frameH - 44.0F;
      float tabsBottom = tabY(Tab.values()[Tab.values().length - 1]) + 28.0F;
      if (profileY >= tabsBottom + 6.0F && sidebar >= 84.0F) {
         float profileX = frameX + 8.0F;
         DrawUtil.drawRound(profileX, profileY, sidebar - 16.0F, 36.0F, 6.0F,
             ColorProvider.rgba(121, 85, 237, lightTheme ? 25 : 42));
         DrawUtil.drawText(Fonts.SFREGULAR.get(), "Owner", profileX + 8.0F, profileY + 7.0F, fg, 10.0F);
         DrawUtil.drawText(Fonts.SFREGULAR.get(), "UID 1  |  Lifetime", profileX + 8.0F, profileY + 21.0F, muted, 8.0F);
      }
      Panel active = panels.get(activeTab);
      active.getAnimationAlpha().setDuration(220L);
      active.getAnimationAlpha().setEasing(Easing.QUINTIC_OUT);
      DrawUtil.drawText(Fonts.SFREGULAR.get(), activeTab.title, active.getX() + 8, frameY + 11, fg, 11);
      String count = active.getModuleComponents().stream().filter(c -> !searchCheck(c.getModule().getName())).count() + " modules";
      DrawUtil.drawText(Fonts.SFREGULAR.get(), count, active.getX() + 85, frameY + 13, muted, 8);
      searchField.setBounds(active.getX() + 8, frameY + 31, Math.max(1,active.getWidth() - 20), 21);
      searchField.render(context, mouseX, mouseY, delta);
      active.render(context.getMatrices(), themeManager.isOpen() ? -10000 : mouseX, themeManager.isOpen() ? -10000 : mouseY, delta);
      themeManager.setX(Math.max(0, frameX + frameW - themeManager.getWidth()));
      themeManager.setY(frameY + 28);
      themeManager.render(context.getMatrices(), mouseX, mouseY, delta);

      if (searchField.isEmpty() && HoverUtil.isHovered(mouseX, mouseY,
            active.getX(), active.getY(), active.getWidth(), active.getHeight())) {
         for (ModuleComponent component : active.getModuleComponents()) {
            if (!component.isHovered()) continue;
            String desc = component.getModule().getDesc();
            if (desc == null || desc.isEmpty()) continue;
            float textWidth = Fonts.SFREGULAR.get().getWidth(desc, 8.0F) + 2.0F;
            DrawUtil.drawText(Fonts.SFREGULAR.get(), desc, (windowWidth - textWidth) / 2.0F,
               Math.max(2.0F, panelY - 13.0F), ColorProvider.rgba(255, 255, 255, 255.0F), 8.0F);
         }
      }

      initCursors();
      long window = mc.getWindow().getHandle();
      if (CursorManager.shouldBeHand()) {
         GLFW.glfwSetCursor(window, handCursor);
      } else if (CursorManager.shouldIBeam()) {
         GLFW.glfwSetCursor(window, ibeamCursor);
      } else if (CursorManager.shouldClick()) {
         GLFW.glfwSetCursor(window, handCursor);
      } else {
         GLFW.glfwSetCursor(window, arrowCursor);
      }
   }

   private void drawControls(float x, float y, float width, int mouseX, int mouseY) {
      float right = x + width - 22.0F;
      boolean closeHover = HoverUtil.isHovered(mouseX, mouseY, x + 6.0F, y + 7.0F, 16.0F, 16.0F);
      boolean settingsHover = HoverUtil.isHovered(mouseX, mouseY, right, y + 7.0F, 16.0F, 16.0F);
      int foreground = lightTheme ? ColorProvider.rgba(70, 65, 85, 255.0F)
         : ColorProvider.rgba(190, 187, 205, 255.0F);
      DrawUtil.drawRound(x + 6.0F, y + 7.0F, 16.0F, 16.0F, 5.0F,
         ColorProvider.rgba(121, 85, 237, closeHover ? 65.0F : 20.0F));
      DrawUtil.drawRound(right, y + 7.0F, 16.0F, 16.0F, 5.0F,
         ColorProvider.rgba(121, 85, 237, settingsHover ? 65.0F : 20.0F));
      DrawUtil.drawText(Fonts.SFREGULAR.get(), "x", x + 12.0F, y + 11.0F, foreground, 8.0F);
      DrawUtil.drawText(Fonts.SFREGULAR.get(), settingsOpen ? "<" : "...", right + 4.0F, y + 10.0F, foreground, 8.0F);
   }

   public boolean searchCheck(String text) {
      return !this.searchField.isEmpty() && !text.replaceAll(" ", "").toLowerCase().contains(this.searchField.text.replaceAll(" ", "").toLowerCase());
   }

   public boolean mouseClicked(double mouseX, double mouseY, int button) {
      if (button == 0 && HoverUtil.isHovered(mouseX, mouseY, frameX + 6, frameY + 7, 16, 16)) {
         initCursors(); GLFW.glfwSetCursor(mc.getWindow().getHandle(), arrowCursor);
         mc.setScreen(null); return true;
      }
      if (button == 0 && HoverUtil.isHovered(mouseX, mouseY, frameX + frameW - 22, frameY + 7, 16, 16)) {
         settingsOpen = !settingsOpen; themeManager.setOpen(false); return true;
      }
      if (settingsOpen) {
         if (settingsView.mouseClicked(mouseX, mouseY, button)) settingsOpen = false;
         return true;
      }
      if (themeManager.isOpen()) { themeManager.mouseClicked(mouseX, mouseY, button); return true; }
      searchField.mouseClicked(mouseX, mouseY, button);
      if (button == 0) {
         for (Tab tab : panels.keySet()) {
            if (!isOverTab(tab, mouseX, mouseY)) continue;
            if (activeTab != tab) {
               activeTab = tab;
               var animation = panels.get(tab).getAnimationAlpha();
               animation.setValue(0.0F);
               animation.reset();
            }
            return true;
         }
      }
      panels.get(activeTab).mouseClicked(mouseX, mouseY, button);
      return super.mouseClicked(mouseX, mouseY, button);
   }

   public boolean mouseReleased(double mouseX, double mouseY, int button) {
      if (settingsOpen) return super.mouseReleased(mouseX, mouseY, button);
      this.themeManager.mouseReleased(mouseX, mouseY, button);

      for (Panel panel : panels.values()) {
         panel.mouseReleased(mouseX, mouseY, button);
      }

      return super.mouseReleased(mouseX, mouseY, button);
   }

   public boolean mouseScrolled(double mouseX, double mouseY, double horizontalAmount, double verticalAmount) {
      if (settingsOpen) return super.mouseScrolled(mouseX, mouseY, horizontalAmount, verticalAmount);
      this.themeManager.mouseScrolled(mouseX, mouseY, horizontalAmount, verticalAmount);
      if (themeManager.isOpen()) return true;

      panels.get(activeTab).mouseScrolled(mouseX, mouseY, horizontalAmount, verticalAmount);

      return super.mouseScrolled(mouseX, mouseY, horizontalAmount, verticalAmount);
   }

   public boolean keyPressed(int keyCode, int scanCode, int modifiers) {
      if (settingsOpen) {
         if (keyCode == GLFW.GLFW_KEY_ESCAPE && !settingsView.isNameFocused()) { settingsOpen = false; return true; }
         settingsView.keyPressed(keyCode, scanCode, modifiers);
         return true;
      }
      if (themeManager.isOpen()) { themeManager.keyPressed(keyCode); return true; }
      if (searchField.isFocused()) { searchField.keyPressed(keyCode, scanCode, modifiers); return true; }
      if (keyCode == GLFW.GLFW_KEY_ESCAPE) {
         initCursors();
         GLFW.glfwSetCursor(mc.getWindow().getHandle(), arrowCursor);
         for (Panel panel : panels.values()) {
            panel.getAnimationAlpha().setValue(0.0F);
            panel.getAnimationAlpha().reset();
         }
      }

      panels.get(activeTab).keyPressed(keyCode, scanCode, modifiers);
      return super.keyPressed(keyCode, scanCode, modifiers);
   }

   public boolean charTyped(char chr, int modifiers) {
      if (settingsOpen) { settingsView.charTyped(chr, modifiers); return true; }
      if (themeManager.isOpen()) { themeManager.charTyped(chr); return true; }
      this.searchField.charTyped(chr, modifiers);
      return super.charTyped(chr, modifiers);
   }

   public boolean shouldPause() {
      return false;
   }

   /** A snapshot in sidebar order. Callers may edit the list without removing tabs. */
   public List<Panel> getPanels() {
      return new ArrayList<>(panels.values());
   }

   public SearchField getSearchField() {
      return this.searchField;
   }

   public ThemeManagerWindow getThemeManager() {
      return this.themeManager;
   }
}
