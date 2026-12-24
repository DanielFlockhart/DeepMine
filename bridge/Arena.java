package deepmine;
import carpet.fakes.ServerPlayerInterface;
import carpet.helpers.EntityPlayerActionPack;
import carpet.helpers.EntityPlayerActionPack.Action;
import carpet.helpers.EntityPlayerActionPack.ActionType;
import carpet.patches.EntityPlayerMPFake;
import com.google.gson.*;
import java.io.*;
import java.net.Socket;
import java.util.*;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.*;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.world.entity.*;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.*;
import net.minecraft.world.level.*;
import net.minecraft.world.phys.*;
import net.minecraft.world.damagesource.DamageSource;

public final class Arena {
    static final Gson JSON=new Gson();
    static Socket socket;
    static BufferedReader input;
    static PrintWriter output;
    static JsonObject setup,rules;
    static ServerLevel level;
    static ServerPlayer[] players=new ServerPlayer[2];
    static float[] damage=new float[2],before=new float[2];
    static boolean[][] held=new boolean[2][3];
    static int age=0,step=0;
    static boolean ready=false, finished=false;
    static final Set<String> viewers = new HashSet<>(Arrays.asList(
        System.getProperty("dm.viewers", "").toLowerCase(Locale.ROOT).split(",")));
    static final Set<ServerPlayer> joined = Collections.newSetFromMap(new WeakHashMap<>());
    static long startAt;
    static final int checkSeconds = Integer.getInteger("dm.spectatorCheck", 0);
    static ServerPlayer observer;

    // Only the operator's opt-in check can wait for or report on a real viewer.
    static boolean loadedViewer(MinecraftServer server, ServerPlayer viewer){
        return viewer != null && !(viewer instanceof EntityPlayerMPFake)
            && server.usesAuthentication() && viewer.getUUID().version() == 4
            && viewers.contains(viewer.getGameProfile().name().toLowerCase(Locale.ROOT))
            && viewer.connection.hasClientLoaded() && viewer.isSpectator()
            && viewer.level() == level && viewer.distanceToSqr(0,101,0) < 32*32;
    }
    static boolean watching(MinecraftServer server){
        if(!server.getPlayerList().getPlayers().contains(observer) || !loadedViewer(server,observer))
            return false;
        for(ServerPlayer fighter:players){
            if(!observer.hasLineOfSight(fighter) ||
                observer.getLookAngle().dot(fighter.getEyePosition().subtract(observer.getEyePosition()).normalize())<0.6)
                return false;
        }
        return true;
    }

    static void spectators(MinecraftServer server) {
        for(ServerPlayer viewer : List.copyOf(server.getPlayerList().getPlayers())) {
            if(viewer instanceof EntityPlayerMPFake) continue;
            String name = viewer.getGameProfile().name();
            if(!viewers.contains(name.toLowerCase(Locale.ROOT))) {
                viewer.connection.disconnect(net.minecraft.network.chat.Component.literal("Private arena"));
                continue;
            }
            if(!viewer.isSpectator()) viewer.setGameMode(GameType.SPECTATOR);
            if(joined.add(viewer))
                server.getCommands().performPrefixedCommand(server.createCommandSourceStack(level),
                    "execute in minecraft:"+rules.get("dimension").getAsString()+" run tp "+name+" 0 107 -5 0 38");
        }
    }
    static String[] names={"Red","Blue"};

    static List<Object> changes=new ArrayList<>();
    public static void changed(Object world,BlockPos pos,net.minecraft.world.level.block.state.BlockState state){
        if(ready && world==level && Math.abs(pos.getX())<=number("size")/2 && Math.abs(pos.getZ())<=number("size")/2)
            changes.add(List.of(pos.getX(),pos.getY()-100,pos.getZ(),pos.getY()-100,BuiltInRegistries.BLOCK.getKey(state.getBlock()).getPath()));
    }
    static final List<List<Object>> heard=List.of(new ArrayList<>(),new ArrayList<>());
    static final List<Object> hits=new ArrayList<>();
    public static void sound(Object world,double x,double y,double z,net.minecraft.sounds.SoundEvent sound,float volume){
        if(!ready || world!=level || volume<=0)return;
        for(int i=0;i<2;i++){
            ServerPlayer p=players[i];
            double distance=Math.sqrt(p.distanceToSqr(x,y,z));
            if(distance<=Math.min(48,sound.getRange(volume)) && heard.get(i).size()<32){
                long bearing=Math.round(Math.atan2(p.getX()-x,z-p.getZ())*8/Math.PI);
                heard.get(i).add(List.of(sound.location().getPath(),bearing,Math.round(distance/4)));
            }
        }
    }
    static float life(Player p){return p.getHealth()+p.getAbsorptionAmount();}
    public static void before(Player p){
        for(int i=0;i<2;i++) if(players[i]==p) before[i]=life(p);
    }
    public static void after(Player p,DamageSource src){
        for(int i=0;i<2;i++) if(players[i]==p && players[1-i]!=null){
            float lost=Math.max(0,before[i]-life(p));
            if(lost==0) return;
            boolean credited=src.getEntity()==players[1-i];
            if(credited)damage[1-i]+=lost;
            hits.add(Map.of("target",i,"amount",lost,"source",src.getMsgId(),"credited",credited));
        }
    }
    static int number(String field){return rules.get(field).getAsInt();}
    public static void close() {
        try {
            if(socket!=null)socket.close();
            if(input!=null)input.close();
        }catch(IOException ignored){
            // The supervisor may already have closed its end.
        }finally{
            if(output!=null)output.close();
        }
    }
    static JsonObject receive() throws IOException {
        String line=input.readLine();
        if(line==null) throw new EOFException();
        return JsonParser.parseString(line).getAsJsonObject();
    }
    static void launch(MinecraftServer server) throws IOException {
        socket=new Socket("127.0.0.1",Integer.getInteger("dm.port"));
        socket.setTcpNoDelay(true);
        input=new BufferedReader(new InputStreamReader(socket.getInputStream()));
        output=new PrintWriter(socket.getOutputStream(),true);
        setup=receive();
        rules=setup.getAsJsonObject("scenario");
        level=server.getLevel(switch(rules.get("dimension").getAsString()){
            case "the_nether" -> Level.NETHER;
            case "the_end" -> Level.END;
            default -> Level.OVERWORLD;
        });
        int r=number("size")/2;
        if(level!=server.overworld()){
            for(int x=-r;x<r;x++)for(int z=-r;z<r;z++)for(int y=60;y<=128;y++)
                level.setBlock(new BlockPos(x,y,z),net.minecraft.world.level.block.Blocks.AIR.defaultBlockState(),2);
        }
        for(JsonElement block:setup.getAsJsonArray("blocks")){
            JsonArray b=block.getAsJsonArray();
            var state=BuiltInRegistries.BLOCK.getValue(Identifier.parse(b.get(4).getAsString())).defaultBlockState();
            for(int y=b.get(1).getAsInt();y<=b.get(3).getAsInt();y++)
                level.setBlock(new BlockPos(b.get(0).getAsInt(),100+y,b.get(2).getAsInt()),state,2);
        }
        int wait = checkSeconds > 0 ? checkSeconds : Integer.getInteger("dm.join",0);
        startAt=System.nanoTime()+wait*1000000000L;
        if(checkSeconds>0) System.out.println("DeepMine spectator check ready");
    }
    static void spawn(MinecraftServer server) throws IOException {
        carpet.CarpetSettings.allowSpawningOfflinePlayers=true;
        for(int i=0;i<2;i++)
            if(!EntityPlayerMPFake.createFake(names[i],server,new Vec3((2*i-1)*(number("distance")/2)+.5,101,.5),180*i-90,0,level.dimension(),GameType.SURVIVAL,false))
                throw new IOException("Unable to spawn "+names[i]);
    }
    static Map<String,Object> stack(ItemStack it){
        return Map.of("id",BuiltInRegistries.ITEM.getKey(it.getItem()).getPath(),"count",it.getCount(),"wear",it.getDamageValue(),"components",it.getComponentsPatch().toString());
    }
    static List<Double> pos(Vec3 v){return List.of(v.x,v.y,v.z);}
    static Map<String,Object> body(Entity e){
        Map<String,Object> m=new HashMap<>();
        m.put("pos",pos(e.position()));m.put("velocity",pos(e.getDeltaMovement()));
        m.put("yaw",e.getYRot());m.put("pitch",e.getXRot());
        m.put("type",BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).getPath());
        if(e instanceof ServerPlayer p){
            m.put("main",stack(p.getMainHandItem()));m.put("offhand",stack(p.getOffhandItem()));
            m.put("armor",List.of(EquipmentSlot.HEAD,EquipmentSlot.CHEST,EquipmentSlot.LEGS,EquipmentSlot.FEET).stream().map(slot->stack(p.getItemBySlot(slot))).toList());
        }
        return m;
    }
    static Map<String,Object> self(ServerPlayer p){
        var m=body(p);
        m.put("health",p.getHealth());m.put("absorption",p.getAbsorptionAmount());
        m.put("hunger",p.getFoodData().getFoodLevel());m.put("ground",p.onGround());
        m.put("sprint",p.isSprinting());m.put("swim",p.isSwimming());m.put("fall",p.fallDistance);
        m.put("blocking",p.isBlocking());m.put("cooldown",p.getAttackStrengthScale(0));
        m.put("effects",p.getActiveEffects().stream().map(Object::toString).toList());
        m.put("active",stack(p.getUseItem()));
        m.put("selected",p.getInventory().getSelectedSlot());
        List<Object> inventory=new ArrayList<>();
        for(int j=0;j<36;j++)inventory.add(stack(p.getInventory().getItem(j)));
        m.put("inventory",inventory);
        return m;
    }
    static Map<String,Object> observe(ServerPlayer p){
        List<Object> nearby=new ArrayList<>(),rays=new ArrayList<>();
        Vec3 eye=p.getEyePosition();
        for(Entity e:level.getAllEntities()){
            if(e!=p && !e.isSpectator() && e.distanceToSqr(p)<=48*48 && p.getLookAngle().dot(e.getEyePosition().subtract(eye).normalize())>=.5 && p.hasLineOfSight(e))
                nearby.add(body(e));
        }
        for(int x=-6;x<=6;x++)for(int y=-4;y<=4;y++){
            Vec3 dir=Vec3.directionFromRotation(p.getXRot()+y*10,p.getYRot()+x*10);
            var hit=level.clip(new ClipContext(eye,eye.add(dir.scale(24)),ClipContext.Block.OUTLINE,ClipContext.Fluid.ANY,p));
            if(hit.getType()==HitResult.Type.BLOCK)
                rays.add(List.of(x,y,pos(hit.getLocation()),hit.getDirection().getName(),BuiltInRegistries.BLOCK.getKey(level.getBlockState(hit.getBlockPos()).getBlock()).getPath()));
        }
        return Map.of("sounds",heard.get(p==players[0]?0:1),"self",self(p),"visible",nearby,"rays",rays,"size",number("size"),"mine",rules.get("mine").getAsBoolean(),"place",rules.get("place").getAsBoolean());
    }
    static void act(int i,JsonObject a){
        ServerPlayer p=players[i];
        EntityPlayerActionPack pack=((ServerPlayerInterface)p).getActionPack();
        pack.turn(a.get("yaw").getAsFloat(),a.get("pitch").getAsFloat());
        pack.setForward(a.get("forward").getAsFloat()).setStrafing(a.get("strafe").getAsFloat());
        pack.setSneaking(a.get("sneak").getAsBoolean()).setSprinting(a.get("sprint").getAsBoolean());
        var inv=p.getInventory();
        if(a.get("glide").getAsBoolean())p.tryToStartFallFlying();
        if(!a.get("slot").isJsonNull())inv.setSelectedSlot(a.get("slot").getAsInt());
        if(!a.get("move").isJsonNull()){
            var pair=a.getAsJsonArray("move");
            int x=pair.get(0).getAsInt(),y=pair.get(1).getAsInt();
            ItemStack temp=inv.getItem(x);inv.setItem(x,inv.getItem(y));inv.setItem(y,temp);
        }
        if(a.get("swap").getAsBoolean())pack.start(ActionType.SWAP_HANDS,Action.once());
        if(a.get("drop").getAsBoolean())pack.start(ActionType.DROP_ITEM,Action.once());
        ActionType[] kinds={ActionType.ATTACK,ActionType.USE,ActionType.JUMP};
        boolean[] next={a.get("attack").getAsBoolean(),a.get("use").getAsBoolean(),a.get("jump").getAsBoolean()};
        if(!rules.get("mine").getAsBoolean() && p.pick(4.5,1,false).getType()==HitResult.Type.BLOCK)next[0]=false;
        if(!rules.get("place").getAsBoolean() && (p.getMainHandItem().getItem() instanceof BlockItem || p.getOffhandItem().getItem() instanceof BlockItem))next[1]=false;
        for(int j=0;j<3;j++)if(held[i][j]!=next[j]){
            // Carpet continuous attack only mines blocks. Interval clicks also strike entities.
            Action action = kinds[j]==ActionType.ATTACK ? Action.interval(1) : Action.continuous();
            pack.start(kinds[j],next[j]?action:null);
            held[i][j]=next[j];
        }
    }
    public static void tick(MinecraftServer server){
        try{
            if(finished || ++age<5)return;
            if(setup==null){launch(server);return;}
            spectators(server);
            if(startAt!=0){
                if(checkSeconds>0 && observer==null){
                    for(ServerPlayer viewer:server.getPlayerList().getPlayers()){
                        if(loadedViewer(server,viewer)){
                            observer=viewer;
                            viewer.sendSystemMessage(net.minecraft.network.chat.Component.literal(
                                "DeepMine: Spectator confirmed. Red vs Blue starts in 4 seconds."));
                            startAt=System.nanoTime()+4000000000L;
                            break;
                        }
                    }
                    if(observer==null && System.nanoTime()>=startAt){
                        output.println(JSON.toJson(Map.of("error","No signed-in spectator joined in time")));
                        close();
                        return;
                    }
                    return;
                }
                if(System.nanoTime()<startAt)return;
                startAt=0;
                spawn(server);
                return;
            }
            if(!ready){
                for(int i=0;i<2;i++){
                    players[i]=server.getPlayerList().getPlayerByName(names[i]);
                    if(!(players[i] instanceof EntityPlayerMPFake))return;
                }
                for(var cmd:setup.getAsJsonArray("commands"))
                    server.getCommands().performPrefixedCommand(server.createCommandSourceStack(level),cmd.getAsString());
                for(var p:players){
                    // Carpet players have no remote client to acknowledge the initial world load.
                    new net.minecraft.network.protocol.game.ServerboundPlayerLoadedPacket().handle(p.connection);
                    if(!p.connection.hasClientLoaded())
                        throw new IllegalStateException("Simulated player failed to load");
                    p.setHealth(number("health"));p.getFoodData().setFoodLevel(number("hunger"));
                }
                ready=true;
            }
            Map<String,Object> frame=new HashMap<>();
            if(step==0)frame.put("catalog",BuiltInRegistries.ITEM.keySet().stream().map(Identifier::getPath).sorted().toList());
            frame.put("observations",Arrays.stream(players).map(Arena::observe).toList());
            frame.put("players",Arrays.stream(players).map(Arena::self).toList());
            frame.put("alive",Arrays.stream(players).map(Entity::isAlive).toList());
            frame.put("damage",damage);
            List<Object> entities=new ArrayList<>();
            for(Entity e:level.getAllEntities())if(!(e instanceof Player))entities.add(body(e));
            frame.put("entities",entities);
            if(checkSeconds>0) frame.put("watching",watching(server));
            frame.put("changes",changes);
            frame.put("hits",hits);
            output.println(JSON.toJson(frame));
            changes.clear();
            hits.clear();
            heard.forEach(List::clear);
            JsonObject response=receive();
            String lobby=System.getProperty("dm.lobby","");
            if(response.has("returnToLobby") && !lobby.isEmpty()){
                finished=true;
                boolean sent=false;
                for(ServerPlayer viewer:server.getPlayerList().getPlayers()){
                    if(joined.contains(viewer) && viewer.isSpectator()){
                        viewer.connection.send(new net.minecraft.network.protocol.common.ClientboundTransferPacket(lobby,25565,Map.of()));
                        sent=true;
                    }
                }
                output.println(JSON.toJson(Map.of("sent",sent)));
                return;
            }
            JsonArray actions=response.getAsJsonArray("actions");
            for(int i=0;i<2;i++)act(i,actions.get(i).getAsJsonObject());
            step++;
        }catch(Exception ex){close();throw new IllegalStateException(ex);}
    }
}
