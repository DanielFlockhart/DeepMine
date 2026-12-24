package deepmine.mixin;
import deepmine.Arena;
import java.util.function.BooleanSupplier;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.*;
import org.spongepowered.asm.mixin.injection.callback.*;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.damagesource.DamageSource;

@Mixin(MinecraftServer.class)
class Clock {
    @Inject(method="stopServer",at=@At("HEAD"))
    private void deepmineClose(CallbackInfo ci) {
        Arena.close();
    }
    @Inject(method="tickServer",at=@At("HEAD"))
    private void deepmineStep(BooleanSupplier more,CallbackInfo ci) {
        Arena.tick((MinecraftServer)(Object)this);
    }
}
@Mixin(Player.class)
class Damage {
    @Inject(method="actuallyHurt",at=@At("HEAD"))
    private void beforeHit(ServerLevel l,DamageSource s,float amount,CallbackInfo ci){
        Arena.before((Player)(Object)this);
    }
    @Inject(method="actuallyHurt",at=@At("RETURN"))
    private void afterHit(ServerLevel l,DamageSource s,float amount,CallbackInfo ci){
        Arena.after((Player)(Object)this,s);
    }
}
@Mixin(net.minecraft.world.level.Level.class)
class Changes {
    @Inject(method="setBlock",at=@At("RETURN"))
    private void changed(net.minecraft.core.BlockPos pos,net.minecraft.world.level.block.state.BlockState state,int flags,int depth,CallbackInfoReturnable<Boolean> result){
        if(result.getReturnValueZ())Arena.changed(this,pos,state);
    }
}
@Mixin(ServerLevel.class)
class Sounds {
    @Inject(method="playSeededSound(Lnet/minecraft/world/entity/Entity;DDDLnet/minecraft/core/Holder;Lnet/minecraft/sounds/SoundSource;FFJ)V",at=@At("HEAD"))
    private void positional(net.minecraft.world.entity.Entity except,double x,double y,double z,net.minecraft.core.Holder<net.minecraft.sounds.SoundEvent> sound,net.minecraft.sounds.SoundSource group,float volume,float pitch,long seed,CallbackInfo ci){
        if(except==null || !except.isSpectator()) Arena.sound(this,except,x,y,z,sound.value(),volume);
    }
    @Inject(method="playSeededSound(Lnet/minecraft/world/entity/Entity;Lnet/minecraft/world/entity/Entity;Lnet/minecraft/core/Holder;Lnet/minecraft/sounds/SoundSource;FFJ)V",at=@At("HEAD"))
    private void attached(net.minecraft.world.entity.Entity except,net.minecraft.world.entity.Entity source,net.minecraft.core.Holder<net.minecraft.sounds.SoundEvent> sound,net.minecraft.sounds.SoundSource group,float volume,float pitch,long seed,CallbackInfo ci){
        if(!source.isSpectator()) Arena.sound(this,except,source.getX(),source.getY(),source.getZ(),sound.value(),volume);
    }
}
